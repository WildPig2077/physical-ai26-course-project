"""Fit the visual student using one training-only LeRobot v3 dataset.

This entry point requires no capture directories, scene metadata, simulator, or held-out images.
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from reader import decode, source, vectors
from train import run


def file_sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def input_fingerprints(root):
    paths = [root / "meta/info.json"]
    for pattern in (
        "meta/episodes/**/*.parquet",
        "data/**/*.parquet",
        "videos/observation.images.front/**/*.mp4",
    ):
        matches = sorted(root.glob(pattern))
        if not matches:
            raise ValueError("Missing " + pattern)
        paths.extend(matches)
    return {p.relative_to(root).as_posix(): file_sha(p) for p in paths}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "dataset",
        type=Path,
        help="Training-only LeRobot v3 root containing meta/info.json",
    )
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument(
        "--expect",
        type=Path,
        help="Require matching input digests and ordered episode hashes",
    )
    ap.add_argument(
        "--reference",
        type=Path,
        help="Compare arrays against a known checkpoint after fitting",
    )
    args = ap.parse_args()
    root = args.dataset.resolve()
    out = args.out.with_suffix(".npz")
    if out.exists() or out.with_suffix(".json").exists():
        raise FileExistsError("Choose an unused output name")
    out.parent.mkdir(parents=True, exist_ok=True)
    info = json.loads((root / "meta/info.json").read_text(encoding="utf-8-sig"))
    assert info["codebase_version"] == "v3.0" and info["fps"] == 60
    assert info["splits"] == {"train": "0:" + str(info["total_episodes"])}
    digests = input_fingerprints(root)
    expected = None
    if args.expect:
        expected = json.loads(args.expect.read_text(encoding="utf-8-sig"))
        if expected["files"] != digests:
            raise ValueError("Dataset fingerprint mismatch")
    features = []
    actions = []
    ids = []
    for ep in range(int(info["total_episodes"])):
        a, p, start = source(root, ep)
        if a.shape != (1615, 8) or not np.isfinite(a).all():
            raise ValueError("Require complete time-aligned demonstrations")
        digest = hashlib.sha256(a.tobytes()).hexdigest()
        if digest in ids:
            raise ValueError("Duplicate command sequence")
        ids.append(digest)
        features.append(vectors(decode(p, start)))
        actions.append(a)
    if expected and expected["action_hashes"] != ids:
        raise ValueError("Training episode hash mismatch")
    fingerprint = dict(files=digests, action_hashes=ids)
    report = run(np.stack(features), np.stack(actions), out)
    report.update(checkpoint_sha256=file_sha(out), input_digest=fingerprint)
    if args.reference:
        with (
            np.load(args.reference, allow_pickle=False) as ref,
            np.load(out, allow_pickle=False) as fitted,
        ):
            assert set(ref.files) == set(fitted.files)
            errs = {}
            for key in sorted(ref.files):
                np.testing.assert_allclose(fitted[key], ref[key], atol=1e-8, rtol=1e-8)
                errs[key] = float(np.max(np.abs(fitted[key] - ref[key])))
            report["refit_max_abs_error"] = errs
            report["reference_sha256"] = file_sha(args.reference)
            print("Max absolute parameter difference", max(errs.values()))
    out.with_suffix(".json").write_text(json.dumps(report, indent=2))
    print("Checkpoint SHA256", report["checkpoint_sha256"])


if __name__ == "__main__":
    main()
