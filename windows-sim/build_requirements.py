"""Derive Windows simulator pins from the course's frozen host environment."""
import argparse
import hashlib
import json
from pathlib import Path
import re


def canonical(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def generate(source, policy_file, output):
    policy = json.loads(policy_file.read_text(encoding="utf-8"))
    excluded = policy["exclude"]
    retained, omitted = {}, {}
    for line in source.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = re.match(r"^([\w.-]+)\s*(?:==|@)", line)
        if not match:
            raise ValueError(f"Unrecognized baseline requirement: {line}")
        name = canonical(match[1])
        if name in retained or name in omitted:
            raise ValueError(f"Duplicate baseline requirement: {name}")
        if name in excluded:
            omitted[name] = {"requirement": line, "reason": excluded[name]}
        else:
            retained[name] = line
    unused = set(excluded) - set(omitted)
    if unused:
        raise ValueError(f"Stale exclusions: {sorted(unused)}")
    additions = policy["windows_additions"]
    if set(additions) & set(retained):
        raise ValueError("Windows additions must not replace baseline pins")
    requirements = list(retained.values()) + [item["requirement"] for item in additions.values()]
    output.write_text("# Generated from requirements-sim.txt; do not edit pins here.\n"
                      "# Install with --no-deps, matching scripts/install_sim_host.sh.\n"
                      + "\n".join(requirements) + "\n", encoding="utf-8")
    groups = {key: [] for key in ('pypi', 'nvidia', 'torch', 'vcs')}
    for line in requirements:
        name = canonical(re.match(r'^([\w.-]+)', line)[1])
        group = ('vcs' if ' @ ' in line else 'nvidia' if name.startswith('isaacsim')
                 else 'torch' if name in ('torch', 'torchvision') else 'pypi')
        groups[group].append(line)
    for group, lines in groups.items():
        output.with_name(f'requirements-{group}.txt').write_text(
            '# Generated; same pins as requirements-windows.txt.\n' + '\n'.join(lines) + '\n', encoding='utf-8')
    manifest = {"source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                "retained": retained, "excluded": omitted, "windows_additions": additions}
    output.with_suffix(".json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Baseline: {len(retained)} retained, {len(omitted)} explicit exclusions, {len(additions)} platform/supplement additions")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[1] / "requirements-sim.txt")
    args = parser.parse_args()
    folder = Path(__file__).resolve().parent
    generate(args.source, folder / "platform-policy.json", folder / "requirements-windows.txt")
