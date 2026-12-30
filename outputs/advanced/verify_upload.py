"""Verify the original output snapshot against its publication manifest."""

import argparse
import hashlib
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--git-only", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    manifest = json.loads((root / "UPLOAD-MANIFEST.json").read_text())
    checked = 0
    failures = []
    for entry in manifest["files"]:
        if args.git_only and entry["storage"] != "git":
            continue
        path = root / entry["path"]
        if not path.is_file():
            failures.append(f"missing: {entry['path']}")
            continue
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            while chunk := stream.read(8 * 1024 * 1024):
                digest.update(chunk)
        if path.stat().st_size != entry["bytes"] or digest.hexdigest() != entry["sha256"]:
            failures.append(f"mismatch: {entry['path']}")
        checked += 1
    for failure in failures:
        print(failure)
    print(f"checked={checked}, failures={len(failures)}")
    raise SystemExit(bool(failures))


if __name__ == "__main__":
    main()
