"""Audit each controller with its own checkout and export paired diagnostics."""
import argparse
import json
from pathlib import Path
import sys

parser = argparse.ArgumentParser()
parser.add_argument('--source-root', type=Path, required=True)
parser.add_argument('--trial-root', type=Path, required=True)
parser.add_argument('--model-dir', type=Path, required=True)
parser.add_argument('--model-sha256', required=True)
parser.add_argument('--pilot-seed', type=int, required=True)
parser.add_argument('--ridge-extra-drop-mm', type=float, choices=(0., 2., 4.), default=0.)
parser.add_argument('--indices', type=int, nargs='+', help='Explicit partial diagnostics only')
parser.add_argument('--out', type=Path, required=True)
args = parser.parse_args()
source = args.source_root.resolve()
trial_root = args.trial_root.resolve()
weight = args.model_dir.resolve() / 'model.npz'
if args.out.exists():
    raise FileExistsError(args.out)
sys.path.insert(0, str(source))
from scripts.diagnostics.house_righting import audit, recovery_compare, rollout

extra_options = {'ridge_extra_drop_mm': args.ridge_extra_drop_mm} if args.ridge_extra_drop_mm else {}
if args.indices is not None:
    extra_options['indices'] = args.indices
checked = audit.batch(trial_root, 'vision', weight, raise_mm=3,
                      pilot_seed=args.pilot_seed, gate_trim=True, recovery=True,
                      refined_handoff=True, model_sha256=args.model_sha256, **extra_options)
model = rollout.load_side_model(weight)
records = []
for row in checked:
    folder = trial_root / f"ep{row['index']:03d}"
    extra, frames = recovery_compare.details((folder, row, None), model)
    records.append(dict(index=row['index'], checked=row, details=extra, frame_sha256=frames))
trial = audit.load(trial_root / 'trial.json')
result = dict(scope='Targeted development batch, not held-out or historical-score reproduction',
              seed=args.pilot_seed, expected_model_sha256=args.model_sha256,
              complete_launch=all(bool(r['checked']['complete_launch']) for r in records),
              source_sha256=trial['source_sha256'], records=records)
args.out.write_text(json.dumps(rollout.yaw.native(result), indent=2, allow_nan=False) + '\n')
print('verified', len(records), 'episodes; supported', sum(r['details']['placed'] for r in records)
      if records and 'placed' in records[0]['details'] else 'see details', flush=True)
