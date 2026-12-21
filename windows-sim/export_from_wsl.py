"""Export source files to a fresh Windows directory; never copy Linux environments."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    destination = args.destination.resolve()
    if destination.exists():
        parser.error(f"Destination already exists; choose a fresh directory: {destination}")
    lab = root / "dependencies/IsaacLab"
    if not (lab / "source/isaaclab/setup.py").is_file():
        parser.error("Initialize dependencies/IsaacLab first.")
    files = [Path(p.decode()) for p in git(root, "ls-files", "-z", "scripts", "packages/simulator", "packages/data_verification", "specs", "queries", "eval", "LICENSE", "requirements-sim.txt").split(b"\0") if p]
    files += [Path("dependencies/IsaacLab") / p.decode() for p in git(lab, "ls-files", "-z").split(b"\0") if p]
    files += [p.relative_to(root) for p in (root / "windows-sim").iterdir() if p.is_file() and p.suffix in {".ps1", ".md", ".py", ".txt", ".json"}]
    # Read the current working files, including local source edits; no credentials,
    # datasets, model checkpoints, .git directories, or Python environments.
    for relative in files:
        source = root / relative
        if not source.is_file():
            continue
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    provenance = {"project_commit": git(root, "rev-parse", "HEAD").decode().strip(),
                  "isaaclab_commit": git(lab, "rev-parse", "HEAD").decode().strip(),
                  "note": "Snapshot of working source files; may include local edits."}
    (destination / "source-version.json").write_text(json.dumps(provenance, indent=2) + "\n")
    print(f"Exported Windows source folder: {destination}")


if __name__ == "__main__":
    main()
