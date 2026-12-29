"""CPU-only checks of a VisualIL checkpoint, a frozen portable ZIP or its dev actions.

Only exact, known source snapshots can be imported from a portable archive.
Reading a development trace additionally requires Pillow. Neither mode starts Sim.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

import numpy as np

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.advanced import house_visual_il as student

FROZEN = {
    # model.npz, original house_visual_il.py
    1: (
        "4e2761731da8f9a9fa1cd19a7f1a30dce2aaf579cfaf3fd1355ba565b559291f",
        "a4abc9170aacf55d2791faa3fea2509049bea02abe78ae0116de94102c8a6dce",
    ),
    2: (
        "6dccbc0665017ed1ec2a27b521ce6369b4354b89a49ce9e373da1e94c1d0eaf6",
        "5fba8cc71662b917eced7aba068345c9351112793b1cae70b55a6ae174fe3209",
    ),
    3: (
        "dc27c9320f8ac975b88367333152059c9e8e6e6e933c7decb9f88bc930b56950",
        "838dc09a4612df5ac88021108d59b4ec5073971426f46e6e71a69336d77a70cb",
    ),
    4: (
        "db42e1aff668968ddee5a1b78780ea186867db9920cefd3dcc3ff388f6b1e1a1",
        "fa15d498171f684189398ede046881c1dcb3116c9b1f780fcfb6e0b365a45230",
    ),
}
PRE_V4_COMMON = "5c5c2e1f493580fd086035987f77c9bbd63bcab14c1d64372a756ee53dd46815"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def verify_reference(summary, version, digest):
    """Bind a reference to its evaluated source and checkpoint before inspecting commands."""
    source = summary["policy_source_sha256"]
    common = student._digest(Path(student.__file__))
    original = FROZEN[version]
    check(
        summary["model_sha256"] == summary["model_files_sha256"]["model.npz"] == digest, "Reference model mismatch"
    )
    if source == {"house_visual_il.py": common}:
        return "common"
    if version <= 3 and source == {"house_visual_il.py": PRE_V4_COMMON}:
        return "common_v1_v3"
    check(
        source == {"house_visual_il.py": original[1]} and digest == original[0],
        "Unknown evaluation source or modified frozen checkpoint",
    )
    return "frozen"


def compare_commands(policy, image, q0, reference, other=None):
    """Check every 8D command, including any hold after the last model row."""
    policy.reset()
    if other is not None:
        other.reset()
    check(
        reference.ndim == 2
        and reference.shape[1] == 8
        and len(reference) > 0
        and reference.dtype == np.float32
        and np.isfinite(reference).all(),
        "Invalid action series",
    )
    rebuilt = []
    for i in range(len(reference)):
        inputs = (image, None, q0) if i == 0 else (None, None, None)
        command = policy.predict(*inputs)
        if other is not None:
            check(command.tobytes() == other.predict(*inputs).tobytes(), f"Portable mismatch at row {i}")
        rebuilt.append(command)
    rebuilt = np.stack(rebuilt)
    error = float(np.max(abs(rebuilt - reference)))
    check(error <= 3e-6, f"Reference commands changed by {error}")
    return dict(
        rows=len(reference),
        max_abs_error=error,
        exact=rebuilt.tobytes() == reference.tobytes(),
        actions_sha256=hashlib.sha256(rebuilt.tobytes()).hexdigest(),
    )


def check_development(directory, policy, model_hash, other=None):
    from PIL import Image
    from scripts.advanced import house_assembly_evidence as evidence

    cases, split = evidence.read_cases(
        Path(__file__).resolve().parents[2] / "docs/advanced-level/splits/dev_cases.json"
    )
    s = json.loads((directory / "summary.json").read_bytes())
    source = verify_reference(s, policy.version, model_hash)
    check(
        s["cases_lf_sha256"] == split["cases_lf_sha256"]
        and s["seed"] == split["seed"]
        and s["policy"] == "vision"
        and s["action_horizon"] == 1
        and s["complete"]
        and s["valid_cases"] == len(cases)
        and s["planned_ids"] == [c["case_id"] for c in cases],
        "Need a complete, ordered visual development run",
    )
    records = []
    for i, (case, row) in enumerate(zip(cases, s["episodes"], strict=True)):
        key = case["case_id"]
        seed = evidence.case_seed(split["seed"], key)
        path = directory / f"ep{i:03d}.npz"
        check(
            row["case_id"] == key
            and row["case_seed"] == seed
            and row["episode"] == i
            and row["trace_file"] == path.name
            and student._digest(path) == row["trace_sha256"]
            and row["start_sha256"] == evidence.validate_start(row["start"], case, seed),
            f"{key} evidence",
        )
        with Image.open(directory / f"ep{i:03d}_start_front.png") as png:
            image = np.array(png)
        check(
            evidence.sha256(image.tobytes()) == row["start"]["cameras"]["front"]["rgb_sha256"], f"{key} first RGB"
        )
        with np.load(path, allow_pickle=False) as trace:
            q0 = trace["joint_pos"][0]
            check(
                trace["case_id"].item() == key
                and trace["case_seed"].item() == seed
                and np.array_equal(q0, row["start"]["joint_pos"])
                and trace["action"].shape == (row["steps"], 8)
                and np.array_equal(trace["policy_call_step"], np.arange(row["steps"]))
                and np.array_equal(trace["visual_inference_step"], [0]),
                f"{key} input or timing",
            )
            records.append(dict(case_id=key, **compare_commands(policy, image, q0, trace["action"], other)))
    return dict(
        evaluated_source=source,
        cases=len(records),
        actions=sum(r["rows"] for r in records),
        identical_cases=sum(r["exact"] for r in records),
        peak_abs_error=max(r["max_abs_error"] for r in records),
        episodes=records,
    )


def unpack_frozen(archive, destination, version):
    """Only materialize the two hash-pinned files. Never execute bundled instructions."""
    # The original v4 portable archive places both files at the ZIP root.
    prefix = "" if version == 4 else f"v{version}/"
    model_name, source_name = prefix + "model.npz", prefix + "house_visual_il.py"
    expected = {model_name, source_name, "README.md", "SHA256SUMS"}
    with ZipFile(archive) as z:
        check(len(z.namelist()) == len(expected) and set(z.namelist()) == expected, "Wrong ZIP members")
        check(all(e.file_size < 2_000_000 for e in z.infolist()), "Unexpected ZIP member size")
        data = {name: z.read(name) for name in expected}
    hashes = {name: hashlib.sha256(content).hexdigest() for name, content in data.items() if name != "SHA256SUMS"}
    lines = data["SHA256SUMS"].decode("ascii").splitlines()
    check(sorted(lines) == sorted(f"{h}  {k}" for k, h in hashes.items()), "ZIP manifest mismatch")
    check((hashes[model_name], hashes[source_name]) == FROZEN[version], "Unknown frozen source or weights")
    source, model = destination / "house_visual_il.py", destination / "model.npz"
    source.write_bytes(data[source_name])
    model.write_bytes(data[model_name])
    spec = importlib.util.spec_from_file_location("_approved_visual_il", source)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return model, mod.VisualIL(model)


def verify(args):
    with tempfile.TemporaryDirectory() as td:
        frozen = None
        if args.package:
            path, frozen = unpack_frozen(args.package, Path(td), args.version)
        if args.model_dir:
            path = args.model_dir / "model.npz"
        digest = student._digest(path)
        if frozen is not None:
            check(digest == FROZEN[args.version][0], "Different checkpoint and portable model")
        policy = student.VisualIL(path, expected_version=args.version)
        report = dict(
            version=policy.version,
            model_sha256=digest,
            frozen_model=digest == FROZEN[args.version][0],
            shared_source_sha256=student._digest(Path(student.__file__)),
            verification_sha256=student._digest(Path(__file__)),
            portable_sha256=student._digest(args.package) if args.package else None,
        )
        # An isolated decoder check. This produces no simulated success evidence.
        if frozen:
            image = np.full((480, 640, 3), [194, 168, 127], dtype=np.uint8)
            image[290:311, 295:326] = [10, 215, 12]
            image[300:321, 226:255] = [189, 40, 36]
            home = np.array(
                [0.0, np.deg2rad(-34.0), 0.0, -0.75 * np.pi, 0.0, 0.5 * np.pi, 0.25 * np.pi, 0.04, 0.04]
            )
            frozen.predict(image, None, home)
            expected = np.vstack([frozen.commands, frozen.commands[-1]])
            report["synthetic_with_hold"] = compare_commands(policy, image, home, expected, frozen)
        if args.reference_dir:
            report["development"] = check_development(args.reference_dir, policy, digest, frozen)
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", type=int, choices=tuple(FROZEN), required=True)
    parser.add_argument("--model-dir", type=Path)
    parser.add_argument("--package", type=Path)
    parser.add_argument("--reference-dir", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if not (args.model_dir or args.package):
        parser.error("Supply --model-dir, --package or both")
    output = json.dumps(verify(args), indent=2, allow_nan=False)
    if args.out:
        with args.out.open("x", encoding="utf8") as dest:
            dest.write(output + "\n")
    print(output)


if __name__ == "__main__":
    main()
