# Advanced Level reproducibility checklist

Start with the [combined reproduction guide](../../REPRODUCE.md) and [pinned datasets and checkpoints](../project-resources.md). The boxes below are a worksheet for each fresh run. The final report uses the [30-case frozen test](house-heldout-v4.md), [matched coverage refits](house-coverage-refit.md), [two-object rotation tests](house-xy-yaw-d-seeds.md), [gap follow-up](house-xy-yaw-gaps.md), [four side controllers](house-grasp-review.md), [independent seven-demo fit](house-seven-recheck.md) and [48 new side starts](house-side-transfer.md). The ACT and historical recovery commands below reproduce separate development experiments.

For the current [development results](house-assembly-baseline.md), follow [VisualIL training and inference](house-visual-il.md), [the bridge displacement control](house-visual-bridge.md) and [coverage verification](house-coverage.md). The separate [XY and yaw diagnostic](house-xy-yaw-reset.md) tests reset poses and observations only. For the end-face start, use the [side recovery protocol](house-side-recovery.md) to compare the same ordered cases. Record the two eight-case reruns separately from the 24-case batches. The 55 demonstrations, original image streams and model weights are stored outside Git. Re-training requires the corresponding local LeRobot dataset.

Use the repository root as the working directory. See the [House Assembly protocol](house-assembly-protocol.md) for the team-defined scoring, reset and pairing rules. The examples below use Bash line continuations. On Windows, use PowerShell backticks or a single line. For a Windows D3D12 launch append `"--kit_args=--/app/vulkan=false --d3d12 --/renderer/multiGpu/enabled=false"` to Isaac Sim commands.

## 1. Record the environment

- [ ] Record `git rev-parse HEAD`, the working tree diff including untracked task files, task and asset hashes, GPU, driver, PhysX settings and environment versions.
- [ ] Check Isaac Sim 5.1.0, the project Isaac Lab and leisaac revisions, and LeRobot 0.4.4. Use the simulator environment for replay and a verification environment with RDF dependencies for the ontology checks.
- [ ] Confirm that the shared Franka template and Entry evaluation file are unchanged. Set `HF_LEROBOT_HOME` explicitly before any new recordings.
- [ ] Use a fresh output directory for each run. Keep raw arrays, logs, configuration and model hashes together.

## 2. Offline and geometry tests

```bash
python -m pytest -q tests/test_house_assembly_success.py tests/test_house_assembly_startup.py \
    tests/test_house_recording_order.py tests/test_house_replay_data.py \
    tests/test_house_assembly_paired.py tests/test_house_assembly_summary.py \
    tests/test_toy_blocks_metrics.py tests/test_toy_blocks_success.py tests/test_external_task_resolver.py

python -m pytest -q tests/test_relative_pose_coverage.py tests/test_object_position_coverage.py \
    tests/test_image_augmentation_and_object_property.py tests/test_rollout_comparison.py \
    tests/test_figures.py tests/test_render.py

python -m pytest -q tests/test_house_visual_il.py tests/test_house_visual_eval.py \
    tests/test_house_visual_bridge.py tests/test_house_stability_probe.py tests/test_house_act_data.py \
    tests/test_house_merge_data.py tests/test_house_assembly_split_safety.py \
    tests/test_house_xy_yaw_pilot.py tests/test_house_xy_yaw_reset.py

python scripts/diagnostics/verify_house_assembly_geometry.py --headless --enable_cameras --device cuda:0 \
    --out outputs/advanced/geometry-check/report.json
```

Check for dependency skips and rerun them in the appropriate environment. The separated and 22 mm offset controls must fail. The centered roof must settle and pass after 30 distinct qualifying steps. Synthetic cases also cover a 7 mm gap, penetration, missing TCP/fingers, repeated calls, a broken hold, and reset isolation.

## 3. Replay the existing eight-dimensional commands

The existing `house_assembly_iter1` batch has 55 saved demonstrations of 775 rows each. These commands use only the numeric shards plus `meta/info.json` and `meta/tasks.parquet`. Do not combine the earlier 885-row pilot, left-side trials, new recordings or different hardware into the same denominator.

```bash
python scripts/diagnostics/replay_house_assembly.py --headless --device cuda:0 \
    --dataset datasets/local/house_assembly_iter1 --start common --seed 101 \
    --out outputs/advanced/replays/common-01/report.json

python scripts/diagnostics/replay_house_assembly.py --headless --device cuda:0 --enable_cameras \
    --dataset datasets/local/house_assembly_iter1 --start common --seed 101 \
    --episodes 0 1 2 3 4 5 9 19 46 --out outputs/advanced/replays/cameras-01/report.json
```

- [ ] Repeat the complete first command in a second directory on the same machine. Check per-episode outcomes and trajectory SHA-256 values. Use a separate comparison for another GPU.
- [ ] To test sensitivity to the preceding episodes, use `--episodes` with the same IDs in reverse or cyclic order and a fresh output directory. Keep the case seed and commands fixed. Compare by ID, never by position in the output list. Report these permutations separately.
- [ ] Verify `complete`, planned IDs, valid counts and every `epNNN.npz` digest. Check 775 applied commands, 776 joint samples including step zero, and 775 post-step poses per object. Report first sustained success, end-of-file success, final load support and wall contacts separately. Do not append extra commands to rescue a failure.
- [ ] In camera mode, `epNNN-SSSS-front.png` and `-wrist.png` show the latest 30 Hz image read at physical step SSSS. A step-775 screenshot corresponds to the step-774 camera sample. Use the step-775 array entry for final physics.
- [ ] For the two left-side pilots, change the dataset to `datasets/local/house_assembly_left2`, add `--task HCIS-HouseAssembly-LeftRefill-v0` and set `--seed 202`.

### Historical controls only

```bash
python scripts/diagnostics/house_recording_order.py --dataset datasets/local/house_assembly_iter1 \
    --seed 101 --num-envs 2 --attempts 56

python scripts/diagnostics/replay_house_assembly.py --headless --device cuda:0 \
    --dataset datasets/local/house_assembly_iter1 --start historical --seed 101 --num-envs 2 --attempts 56 \
    --out outputs/advanced/replays/history-01/report.json

python scripts/diagnostics/replay_house_assembly.py --headless --device cuda:0 \
    --dataset datasets/local/house_assembly_iter1 --start first-state --seed 101 \
    --out outputs/advanced/replays/first-state-01/report.json
```

The inferred lighting sequence is conditional on a single uninterrupted collection. One absent slot has no stored commands or independently verified outcome. Historical mode reconstructs the first five controls, then applies the recorded actions only. The first-state diagnostic inserts a recorded joint position and zero velocity. Neither diagnostic is a student reset.

## 4. New recordings and coverage

Use a new dataset ID. Keep new starts separate from older ones. The number requested by `--num_demos` counts attempts. Record the actual number saved, the batch seed, all attempted scene IDs, instructions and outcomes. Archive the simulator log. The current `--attempt-log-dir` option is specific to Toy Blocks.

```bash
python scripts/datagen/generate.py --task HCIS-HouseAssembly-SingleArm-v0 --num_demos 1 --num_envs 1 \
    --step_hz 1000 --seed 101 --device cuda:0 --enable_cameras --headless --record --use_lerobot_recorder \
    --dataset_file outputs/advanced/record-check/diagnostic.hdf5 --lerobot_dataset_repo_id local/house_assembly_check
```

- [ ] Replay the isolated sample with `--start common`. Verify five open home steps, first recorded angles, the commanded gripper changes at zero-based rows 215 and 640, and bilateral contact during transport. Decode both 60 fps videos and verify the 30 Hz source-image cadence independently of compression.
- [ ] Audit training data against both frozen lists. Keep the current split manifests unchanged. Verify both absolute position and relative displacement before and after any refill.
- [ ] Verify the audit reads all expected starts. With the original 55 demonstrations, expect `audited_episodes=55` and `leak_count=0` at 10 mm. This checks the first saved root XY of both blocks against requested XY. It cannot rule out other forms of overlap. For a new split, pass a separate `--out-dir` to `generate`. Both dataset merging and split generation reject occupied destinations.

```bash
python scripts/advanced/house_assembly_splits.py audit --dataset datasets/local/house_assembly_iter1 \
    --splits docs/advanced-level/splits/dev_cases.json docs/advanced-level/splits/heldout_cases.json

python scripts/store.py ingest --dataset datasets/local/house_assembly_iter1 --task HCIS-HouseAssembly-SingleArm-v0
python scripts/store.py verify --store stores/house_assembly_iter1 \
    --spec docs/advanced-level/specs/object_pose.ttl docs/advanced-level/specs/relative_pose.ttl
python scripts/store.py query --store stores/house_assembly_iter1 --query-file queries/uncovered_relative_pose.rq
```

## 5. Fixed-case evaluation

### Development run with image and support checks

Use the following ACT settings for the diagnostic baseline evaluated on the same 20 development scenes as VisualIL. Use a fresh output path and the training revision of the videos, state and action files. The ImageNet ResNet-18 initialization uses the PyTorch cache. Set `--torch-home` if the weights reside in a separate cache.

```bash
python scripts/advanced/train_house_assembly_act.py --dataset datasets/local/house_assembly_iter1 \
    --seed 42 --steps 2000 --batch-size 12 --chunk-size 100 --lr 0.00005 --backbone-lr 0.00001 \
    --out-dir outputs/advanced/act-55
python scripts/advanced/eval_house_visual_il.py --headless --device cuda:0 --enable_cameras \
    --policy act --action-horizon 20 --model-dir outputs/advanced/act-55 --out-dir outputs/advanced/dev-act
python scripts/advanced/audit_house_visual_il.py --model-dir outputs/advanced/act-55 \
    --run-dir outputs/advanced/dev-act --out outputs/advanced/audit-act.json
```

For a VisualIL run, use its own model and run directories when calling `audit_house_visual_il.py`. Full validation reads the entire RGB archive. An audit with `--trace-only` cannot establish image integrity. These development runs do not determine a formal ranking. The release includes input consistency checks and a video-content cache key added after the original ACT run. The reported hashes identify the original runs.

### Matched ACT configurations

Use the project ACT training output with `model/config.json`, `model/model.safetensors` and `stats.npz`. Record the data revision, optimizer settings, training seed, update count and initialization. Replace the model and output paths below with the run being checked.

```bash
python scripts/advanced/eval_house_assembly_paired.py --headless --device cuda:0 --enable_cameras \
    --model-dir outputs/advanced/model-a --cases docs/advanced-level/splits/dev_cases.json \
    --episode-length-s 20 --action-horizon 20 --out-dir outputs/advanced/eval-a \
    --rollout-log outputs/advanced/eval-a.jsonl

python scripts/advanced/summarize_experiments.py --eval A=outputs/advanced/eval-a \
    --eval B=outputs/advanced/eval-b --out-dir outputs/advanced/paired

python scripts/store.py compare --store stores/house_assembly_iter1 \
    --spec docs/advanced-level/specs/object_pose.ttl docs/advanced-level/specs/relative_pose.ttl \
    --rollout-log outputs/advanced/eval-a.jsonl
```

- [ ] Produce both A and B on the same host and GPU, each in its own directory. Verify the two JSONL files, two first-frame PNG files per case, `summary.json` and all NPZ traces. Inspect `paired_results.json` and `evaluation_summary.md`. Require a complete matched set before ranking.
- [ ] Run the cases in frozen split order. The log may be sorted for display, but each episode index must still identify the same case in the split.
- [ ] A shorter run or a partial list is diagnostic. The same checkpoint and horizon test repeatability. Compare different horizons only on development cases with the same checkpoint. Compare different models at the same horizon.
- [x] Freeze the selected configuration and evaluate one model on the 30 held-out cases. See the [complete command and audit](house-heldout-v4.md). The original 55-demonstration v4 ran all cases in manifest order. Retain the interrupted 18-case run separately. These cases have now been observed.
- A single frozen VisualIL evaluation has `rankable=false`. It provides no paired checkpoint ranking. Keep comparisons and tuning on the development split.
- [ ] Keep any `scripts/rollout.py --task eval/house_assembly_eval.py` compatibility run separate. It samples its own scene distribution, uses a different reset sequence and requires a native LeRobot processor bundle.

## 6. Submission records

- [ ] Record source, dataset and final model revisions, the split [hash manifest](splits/sha256.json) and evaluation evidence.
- [ ] Verify access and remove personal identifiers from shared material. Do not publish development logs with local paths.
