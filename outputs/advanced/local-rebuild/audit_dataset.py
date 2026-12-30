"""Full-frame audit for the new local batch; never overwrite earlier reports."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import av
import numpy as np
from PIL import Image
from scripts.advanced.house_visual_il import read_demonstrations
from scripts.advanced.house_assembly_splits import audit_dataset_leakage
from scripts.diagnostics.house_replay_data import read_dataset

parser = argparse.ArgumentParser()
parser.add_argument('--dataset', type=Path, required=True)
parser.add_argument('--out', type=Path, required=True)
args = parser.parse_args()
args.out.mkdir(exist_ok=False)
rows, sources = read_dataset(args.dataset)
uv, actions, visual_sources = read_demonstrations(args.dataset)
leaks = audit_dataset_leakage(args.dataset, [Path('docs/advanced-level/splits/dev_cases.json'), Path('docs/advanced-level/splits/heldout_cases.json')])
report = dict(dataset=args.dataset.name, saved_episodes=len(rows), rows=int(sum(len(row['action']) for row in rows.values())), action_shape=list(actions.shape),
              gripper_switch_rows=[(np.flatnonzero(np.diff(a[:, 7])) + 1).tolist() for a in actions], first_green_red_uv=uv.tolist(),
              split_audit=dict(audited_episodes=len(rows), leak_count=len(leaks), leaks=leaks, tolerance_m=.01),
              videos={}, source_sha256=dict(sources, **visual_sources))
assert actions.shape == (len(rows), 775, 8)
assert all(len(row['state']) == 775 for row in rows.values())
for name in ('front', 'wrist'):
    path, = (args.dataset / 'videos' / f'observation.images.{name}').rglob('*.mp4')
    count, identical, previous = 0, 0, None
    with av.open(str(path)) as container:
        assert container.streams.video[0].average_rate == 60
        for index, frame in enumerate(container.decode(video=0)):
            assert abs(float(frame.time) - index / 60) < 1e-5
            rgb = frame.to_ndarray(format='rgb24')
            assert rgb.shape == (480, 640, 3)
            if index % 775 == 0:
                Image.fromarray(rgb).save(args.out / f'ep{index // 775:03d}-{name}-first.png')
            if previous is not None and np.array_equal(rgb, previous):
                identical += 1
            previous = rgb
            count += 1
    assert count == report['rows']
    Image.fromarray(previous).save(args.out / f'{name}-last.png')
    report['videos'][name] = dict(decoded_frames=count, fps=60, rgb_shape=[480, 640, 3], identical_consecutive_frames=identical)
    report['source_sha256'][path.relative_to(args.dataset).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
report['complete'] = True
(args.out / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps({k: v for k, v in report.items() if k not in ('source_sha256', 'first_green_red_uv')}, indent=2))
if leaks:
    raise SystemExit('Near-duplicate split overlap: do not train this unfiltered dataset')
