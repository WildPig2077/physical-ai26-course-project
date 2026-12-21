"""Guard the Windows port against omitted or silently upgraded baseline pins."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('windows_requirements', ROOT / 'windows-sim/build_requirements.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


def test_every_baseline_requirement_is_preserved_or_explicitly_excluded(tmp_path):
    output = tmp_path / 'requirements-windows.txt'
    builder.generate(ROOT / 'requirements-sim.txt', ROOT / 'windows-sim/platform-policy.json', output)
    manifest = json.loads(output.with_suffix('.json').read_text())
    baseline = {line.strip() for line in (ROOT / 'requirements-sim.txt').read_text().splitlines()
                if line.strip() and not line.lstrip().startswith('#')}
    kept = set(manifest['retained'].values())
    omitted = {item['requirement'] for item in manifest['excluded'].values()}
    assert kept.isdisjoint(omitted)
    assert kept | omitted == baseline
    assert manifest['retained']['h5py'] == 'h5py==3.16.0'
    assert manifest['retained']['ml-dtypes'] == 'ml_dtypes==0.5.4'
    assert all(item['reason'] for item in manifest['excluded'].values())
    grouped = []
    for group in ('pypi', 'torch', 'nvidia', 'vcs'):
        grouped += [line for line in output.with_name(f'requirements-{group}.txt').read_text().splitlines()
                    if line and not line.startswith('#')]
    assert len(grouped) == len(set(grouped))
    assert set(grouped) == kept | {item['requirement'] for item in manifest['windows_additions'].values()}


def test_invalid_baseline_syntax_cannot_be_silently_dropped(tmp_path):
    source = tmp_path / 'source.txt'
    source.write_text('numpy>=2\n')
    policy = tmp_path / 'policy.json'
    policy.write_text('{"exclude": {}, "windows_additions": {}}')
    with pytest.raises(ValueError, match='Unrecognized baseline'):
        builder.generate(source, policy, tmp_path / 'out.txt')


def test_stale_exclusions_require_explicit_review(tmp_path):
    source = tmp_path / 'source.txt'
    source.write_text('numpy==1.26.0\n')
    policy = tmp_path / 'policy.json'
    policy.write_text('{"exclude": {"removed-package": "Linux only"}, "windows_additions": {}}')
    with pytest.raises(ValueError, match='Stale exclusions'):
        builder.generate(source, policy, tmp_path / 'out.txt')
