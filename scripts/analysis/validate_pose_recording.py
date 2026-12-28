"""Validate Toy Blocks pose sidecars and their saved LeRobot source-step mapping."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages/simulator/src"))
from simulator.utils.pose_recording import validate_poses


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pose_dir", type=Path)
    parser.add_argument("--dataset", type=Path, help="Actual LeRobot root after moving the dataset")
    args = parser.parse_args(argv)
    try:
        report = validate_poses(args.pose_dir, args.dataset)
    except (OSError, ValueError, KeyError, TypeError, ImportError) as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(bool(report["issues"]))


if __name__ == "__main__":
    sys.exit(main())
