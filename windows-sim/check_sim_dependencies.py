"""Verify the generated Windows freeze; distinguish baseline conflicts from missing dependencies."""
import hashlib
import json
from importlib import metadata
from pathlib import Path
import sys

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name


def check(folder):
    manifest = json.loads((folder / 'requirements-windows.json').read_text(encoding='utf-8'))
    source = folder.parent / 'requirements-sim.txt'
    errors, warnings = [], []
    if hashlib.sha256(source.read_bytes()).hexdigest() != manifest['source_sha256']:
        errors.append('Baseline changed; regenerate requirements-windows.txt before installing.')
    expected = dict(manifest['retained'])
    expected.update({k: v['requirement'] for k, v in manifest['windows_additions'].items()})
    for name, line in expected.items():
        requirement = Requirement(line)
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            errors.append(f'MISSING BASELINE PACKAGE: {line}')
            continue
        if requirement.url:
            direct = json.loads(dist.read_text('direct_url.json') or '{}')
            wanted = requirement.url.split('@')[-1].split('#')[0]
            if direct.get('vcs_info', {}).get('commit_id') != wanted:
                errors.append(f'Wrong source commit for {name}: expected {wanted}')
        elif not requirement.specifier.contains(dist.version, prereleases=True):
            errors.append(f'BASELINE VERSION MISMATCH: {line}; installed {dist.version}')
    for name in ('isaaclab', 'isaaclab-assets', 'isaaclab-contrib', 'isaaclab-mimic', 'isaaclab-rl', 'isaaclab-tasks', 'simulator'):
        try:
            dist = metadata.distribution(name)
            direct = json.loads(dist.read_text('direct_url.json') or '{}')
            if not direct.get('dir_info', {}).get('editable'):
                errors.append(f'{name} must be installed from editable course sources')
        except metadata.PackageNotFoundError:
            errors.append(f'MISSING EDITABLE PACKAGE: {name}')
    # Check active runtime requirements. Conflicting declarations between two
    # correctly frozen baseline versions are visible warnings, never hidden.
    # Missing dependencies and deviations from the freeze are always errors.
    for owner in expected:
        try:
            dist = metadata.distribution(owner)
        except metadata.PackageNotFoundError:
            continue
        for declaration in dist.requires or []:
            req = Requirement(declaration)
            if req.marker and not req.marker.evaluate({'extra': ''}):
                continue
            name = canonicalize_name(req.name)
            try:
                installed = metadata.version(name)
            except metadata.PackageNotFoundError:
                errors.append(f'{owner}: missing runtime dependency {req}')
                continue
            if req.specifier and not req.specifier.contains(installed, prereleases=True):
                message = f'{owner} {dist.version} requires {req}; installed {installed}'
                if owner in manifest['retained'] and name in manifest['retained']:
                    owner_pin = Requirement(expected[owner])
                    dependency_pin = Requirement(expected[name])
                    if owner_pin.specifier.contains(dist.version) and dependency_pin.specifier.contains(installed):
                        warnings.append(message)
                        continue
                errors.append(message)
    for message in dict.fromkeys(warnings):
        print('BASELINE METADATA CONFLICT: ' + message)
    for message in dict.fromkeys(errors):
        print('ERROR: ' + message, file=sys.stderr)
    if errors:
        return 1
    print(f'PASS: {len(expected)} pinned Windows requirements and seven editable packages verified.')
    print('Metadata conflicts reproduce the frozen baseline; simulator startup and recording still require runtime checks.')
    return 0


if __name__ == '__main__':
    raise SystemExit(check(Path(__file__).resolve().parent))
