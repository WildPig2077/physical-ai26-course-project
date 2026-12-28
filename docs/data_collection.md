# Data Collection

This guide describes how demonstrations are recorded for a task. The
repository provides two data-collection methods, a scripted state machine and
keyboard teleoperation. Either one is used, with its parameters and the task
settings adjusted as needed, to record a LeRobot v3 dataset. The dataset is then
inspected and verified (step 3 of [Getting Started](getting_started.md)),
used for training ([LeRobot Training](lerobot_training.md)), and later
compared with rollout results.

> **Run on:** the simulator environment
> ([Getting Started §3.4](getting_started.md#34-launch-the-simulator)). Every
> recording command needs `--enable_cameras`, because the dataset contains
> camera images.

Every section starts with one of two labels:

- **Required**: something to do or follow.
- **Background**: an explanation that the required steps depend on. It
  contains no work items.

## 1. The two methods

**Background**

| | State machine | Keyboard teleoperation |
|---|---|---|
| Script | `scripts/datagen/generate.py` | `scripts/teleop.py` |
| Who controls the robot | A scripted controller, one per task, in `packages/simulator/src/simulator/datagen/state_machine/<task>.py` | A person, through `FrankaKeyboard` (`packages/simulator/src/simulator/devices/franka_keyboard.py`) |
| Which episodes are saved | Those that pass the state machine's `check_success` | Those that the operator marks with **N** |
| Display | GUI or `--headless` | GUI only |
| Typical use | Many episodes with consistent motion | Fewer episodes with human-like variation, or a task without a state machine |

Both scripts use the same robot and action setup as rollout
(`use_joint_position_actions()`, [section 4](#4-adjusting-the-collection)), and
both record with the repository's LeRobot recorder
([section 5](#5-the-recorder-and-the-dataset)).

The three predefined tasks:

| | Cup stacking | Cutlery arrangement | Toy blocks collection |
|---|---|---|---|
| Task id | `HCIS-CupStacking-SingleArm-v0` | `HCIS-CutleryArrangement-SingleArm-v0` | `HCIS-ToyBlocksCollection-SingleArm-v0` |
| Task configuration | [`cup_stacking_env_cfg.py`](../packages/simulator/src/simulator/tasks/cup_stacking/cup_stacking_env_cfg.py) | [`cutlery_arrangement_env_cfg.py`](../packages/simulator/src/simulator/tasks/cutlery_arrangement/cutlery_arrangement_env_cfg.py) | [`toy_blocks_collection_env_cfg.py`](../packages/simulator/src/simulator/tasks/toy_blocks_collection/toy_blocks_collection_env_cfg.py) |
| Scene objects | `blue_cup`, `pink_cup` | `plate`, `fork`, `knife` | `green_block`, `blue_block`, `red_block`, `storage_box` |
| Success check (`success` term) | Blue cup within 2 cm of the pink cup in x and in y, and 8–10 cm higher | Fork and knife each inside a 10 cm × 10 cm square centred 12 cm from the plate centre: fork at smaller x (the robot's left, the right side of the front image), knife at larger x | Every block inside the storage box footprint (0.296 m × 0.209 m) shrunk by 1 cm on each side, in the box's own frame, and 0–11 cm above the box bottom |
| Task text, objects referred to by name | `pick up the blue cup and place it on the pink cup.` | `place the fork on the left and the knife on the right of the plate.` | `pick up the bridge, the cylinder and the triangle and place them into the storage box.` |
| Task text, objects referred to by color | `pick up the blue object and place it on the pink object.` | `place the pink object on the left and the orange object on the right of the plate.` | `pick up the green object, the blue object and the red object and place them into the storage box.` |

Every reset moves the objects by a few centimetres, changes the intensity and
color temperature of the scene light `rect_light`, and picks how the
episode's task text refers to the objects: by name or by color
([section 4](#4-adjusting-the-collection)). The task text is built from the
configuration's `task_description_template` and the phrases in
`object_references`; the recording configurations use the name form 99% of the time and the color form 1%. The
success check looks only at the object positions at one moment; it does not
know whether the gripper still holds an object.

## 2. Record with the state machine

**Required** when the state machine is used.

```bash
python scripts/datagen/generate.py \
    --task HCIS-CupStacking-SingleArm-v0 \
    --num_demos 50 \
    --device cuda --enable_cameras --headless \
    --record --use_lerobot_recorder \
    --lerobot_dataset_repo_id ${HF_USER}/cup-stacking-demos
```

| Option | Meaning |
|---|---|
| `--task` | One of the three task ids. |
| `--num_demos` | Number of attempts, successful or not (required, at least 1). Counted over all environments and rounded up to whole rounds of `--num_envs`. |
| `--num_envs` | Environments simulated in parallel (default 1); see below. |
| `--record --use_lerobot_recorder --lerobot_dataset_repo_id ${HF_USER}/<repo_name>` | Record into `datasets/${HF_USER}/<repo_name>`. Without `--record`, the state machine runs and nothing is saved. |
| `--resume` | Append to an existing dataset with the same id. Its episodes count toward `--num_demos`. |
| `--seed` | Random seed of the environment; by default the current time. |
| `--headless` | Run without a window, which is faster. |

In each attempt, the state machine reads the object positions after the reset,
moves through its phases (for example hover, approach, grasp, lift, move,
lower, release), and judges the result with its own `check_success`. An
attempt is aborted when an object falls below the table. The script prints
`[Data Usage] <attempt>/<num_demos> success` or `fail` per attempt and the
list of successful attempts at the end. Not every attempt succeeds, so the
dataset usually has fewer episodes than `--num_demos`.

With `--num_envs N`, the N environments run one attempt each per round, side by
side in one scene, each with its own randomized object positions, light and
task wording. The state machine steps them together, and the round ends when
it has finished its phases (or when an object falls in any environment). Each
environment is then judged on its own: the round prints
`Round done: <k>/<N> envs succeeded` and records the k successful episodes.
More environments record faster until the GPU is full; each one renders its
own cameras.

### 積木與收納盒逐步位姿（選用，#35）

**官方預設。** LeRobot v3 逐列保留三顆積木的步後 Root XYZ；RGB 與九維狀態取自步前。預設沒有逐步收納盒位姿與物件旋轉，不可將同列 XYZ 直接當成 RGB 的同步標籤。

**本組新增。** 狀態機與人工錄製可加 `--pose-log-dir <新目錄>`，把四件物件的步前／步後 Root 位姿、相機來源時點及保存索引寫在資料集外。此選項目前限註冊的積木任務、LeRobot Recorder、雙相機及每控制步一個物理步；不修改學生輸入、八維動作或公開評測。相機更新時讀取實際外參，沿用原相機頻率，不額外渲染。欄位依 [#35 真值規格第 3 節](entry-level/ground-truth-collection.md#3-讓影像動作和接觸對得起來)；尚未補齊接觸、TCP、深度與遮罩，也未宣告 #35 驗收完成。

```bash
export PYTHONPATH="$PWD/packages/simulator/src${PYTHONPATH:+:$PYTHONPATH}"
python scripts/datagen/generate.py \
    --task HCIS-ToyBlocksCollection-BridgeCompound-SingleArm-v0 \
    --num_envs 1 --num_demos 2 --seed 17 --device cuda \
    --enable_cameras --headless --record --use_lerobot_recorder \
    --lerobot_dataset_repo_id local/blocks-pose-pilot-001 \
    --attempt-log-dir outputs/entry-level/blocks-pose-pilot-001 \
    --pose-log-dir outputs/entry-level/blocks-pose-pilot-001/poses
```

人工錄製使用 `scripts/teleop.py` 的原指令另加同一選項。每次使用新的位姿目錄；既有 `manifest.json` 不覆寫，舊示範不會自動補出位姿。位姿目錄不可位於 LeRobot 資料集內，也不可包含資料集。搭配 `--attempt-log-dir` 時保存來源嘗試鍵；本次未變更人工追蹤功能，該整合另見 PR #53。

| 欄位（本組量測） | 單位與時點 | 驗證方式 |
|---|---|---|
| `manifest.json` | 環境局部座標、位置 m、四元數 `wxyz`、控制步長 s、來源程式及實際資料集路徑 | 依 T003 另留 code commit、命令和批次版本；資料移動後以驗證器 `--dataset` 指定新路徑 |
| `poses.jsonl` 的 `reset`／`step` | 從 reset 第 0 步起，含前五步；四件物件各 `[x,y,z,qw,qx,qy,qz]`，步前／步後時間 s | 檢查缺步、重複、串回合、有限值及單位四元數 |
| `cameras.front/wrist` | 每台自己的影格 ID、感測器時鐘、來源步、來源物件位姿、K（px）、環境局部光學外參（ROS 右／下／前） | 沿用同一影格時保留當時外參及物件位姿；用來源步驗證，不以列號除以二推定 |
| `frame_index`／`export` | 前五步無資料列；保存時才關聯實際 `saved_episode_index` | 回讀 LeRobot 對應列，三顆 XYZ 須符合步後位姿；失敗／未保存不補造索引 |

**本機離線驗證。** 錄製結束並關閉 Recorder 後，在一般環境執行。讀取原檔，不下載、不修復資料：

```bash
python scripts/analysis/validate_pose_recording.py outputs/entry-level/blocks-pose-pilot-001/poses
# 資料集搬移時：同一指令再加 --dataset datasets/local/blocks-pose-pilot-001
```

退出 `0` 表示位姿、相機來源與已保存資料列的結構對應通過；`1` 表示未封口等可列出的問題；`2` 表示缺檔、錯步、位姿／時間或回讀比對錯誤。`structural_alignment_passed` 不代表視覺投影、reset 殘影、接觸、示範品質或八維重播通過。相機時鐘容許量固定為控制步長的 1/10，用於浮點時鐘比對且小於半步，不能拿來當 T026 的重播容差。

**本次驗證狀態。** 一般環境以合成物理狀態、兩環境兩回合、前視 30 Hz／腕部 60 Hz 的來源序列及真實 Parquet 回讀檢查；這不是 Isaac Sim 實測。正式採用前先各錄一成一敗，依 T017 檢查畫面內容、依 #35 驗投影，並對照開／關記錄的軌跡與成本，結果另按批次保存。正式驗收勾選保持不變。

### 積木入盒逐次追蹤（T007–T014）

作業 §5.4 要求蒐集及檢視 LeRobot v3 示範。本組在積木入盒的狀態機錄製加上 `--attempt-log-dir`，依 [T004 契約](entry-level/attempt-record-contract.md) 把每個環境的嘗試和寫入索引記在資料集外。採用狀態由品質驗收決定。兩個環境、雙相機及故障測例的結果與適用範圍見 [T013 驗收報告](entry-level/attempt-tracking-validation.md)。

從已啟用的模擬器環境與包含此功能的專案工作樹執行。每次指定新的批次名稱和資料集 ID。正式錄製前先依 [T003 範本](entry-level/experiment-log-template.md) 在批次目錄準備 `log.md`，記錄工作樹、版本、實際載入路徑與命令。`batch.json` 保存錄製端參數和已開始輪數，完整版本依據見 `log.md`。

```bash
python scripts/datagen/generate.py \
    --task HCIS-ToyBlocksCollection-BridgeCompound-SingleArm-v0 \
    --num_envs 2 --num_demos 4 --seed 17 --device cuda \
    --headless --enable_cameras --record --use_lerobot_recorder \
    --lerobot_dataset_repo_id local/blocks-pilot-001 \
    --attempt-log-dir outputs/entry-level/blocks-pilot-001
```

在一般環境對帳，需有 `pyarrow`。命令回傳 `0` 代表帳目一致，`1` 代表有可定位的紀錄差異或尚待確認的寫入，`2` 代表輸入無法讀取。資料集搬移時用 `--dataset <路徑>` 指向實際目錄。對帳舊批且資料集已追加時，用 `--episode-end <該批結束後的累計筆數>` 指定索引上界，該值來自批次當時保存的回讀筆數。

```bash
python scripts/analysis/summarize_attempts.py outputs/entry-level/blocks-pilot-001
python scripts/analysis/summarize_attempts.py outputs/entry-level/blocks-pilot-001 --verify-first-frame
```

預設對帳檢查已開始輪次的全部環境鍵、寫入狀態、索引與影格數。輪次與環境以無前導零的十進位整數識別。reset 與有效首幀需記三顆積木及盒子的位姿。缺值用 `missing_reasons` 記相應欄位，例如 `first_frame.storage_box` 或 `reset.objects.red_block.rot`。舊批缺少已開始輪數時，從嘗試與場景紀錄推回最後一輪。`--verify-first-frame` 另外從 Parquet 回讀已保存示範的首列，逐顆比對環境局部 XYZ，絕對容差為 0.000001 m，可發現首列位置有差異的等長索引互換。同位置的示範可能無法只靠這項檢查區分。雙視角及首末列的完整回讀用 [T013](entry-level/attempt-tracking-validation.md)。

錄製中可先看該批的 `attempts.csv`，每個環境的一次嘗試各佔一列。`running / pending` 表示該列尚未完成判定及匯出。影格欄位會隨錄製檢查點更新，正在執行的列即使暫時顯示 0 幀，也要等該次嘗試結束後再判讀。終端的 `task`、`end_judgement` 與 `end_reason` 分列任務結果、結尾判定和停止原因。等待程式退出後再執行對帳，確認實際寫入數。未處理的錄製例外會回傳非零碼。

例如要從資料集 episode `0` 反查，在該批的 `attempts.csv` 找 `write_status=written` 且 `saved_episode_index=0` 的列，讀取 `run_id + round_id + env_id`。再用 `scene_ref` 找到 `scenes.jsonl` 的 reset 與首筆有效影格。步號從 reset 完成的第 0 步起算。reset 與首幀各自記收納盒的環境局部 XYZ（m）及朝向（wxyz，無單位）。未取得首幀者在 `missing_reasons` 交代原因。LeRobot 的兩視角影片可能把多筆 episode 放進同一 MP4，回讀時以 episode 索引及首末資料列定位。

| 本組紀錄 | 如何判讀及回查 |
|---|---|
| `attempt_status`、`sm_result` | 目前錄製器只量測結尾判定，供寫入使用。缺少限時內首次達標的證據時，正常結束或自身掉落的任務結果記 `unknown` 並附原因，受牽連或手動停止記 `aborted`。結尾判定缺值時查 `missing_reasons.sm_result`，區分未執行與判定異常。 |
| `last_stage`、`failure_stage` | `last_stage` 記最後執行的教師階段。觀察到本環境的物件掉落時，`failure_stage` 記觀察到掉落的階段。 |
| `no_frames`、`discarded`、`write_failed` | 核對有效影格數、結尾判定與 `write_reason`。零影格和已丟棄的緩衝不分配 episode 索引。 |
| `unconfirmed` | 保留原始日誌與資料集，回讀 Parquet 和兩台相機，核對能否定位實際索引。證據不足時留待確認。 |
| `written`、`included` | `written` 有確認的 episode 索引。採用須具備確認寫入、結尾判成功、記有獨立證據的首次達標步及品質驗收。`(first_success_step - start_step) × step_dt_s` 須在 60 秒內，剛好 60 秒有效。驗收後填 `included=True` 與品質通過的 `inclusion_reason`。`awaiting_` 開頭的理由（如 `awaiting_quality_review`、`awaiting_readback`、`awaiting_export`）是本組保留的待驗狀態，不能用來採用；介面拒絕此操作，T012 對手改 CSV 亦報錯、採用計 0 並列待驗。排除須附理由，空值表示待驗。歷史採用標記缺首次達標步時，對帳保留原始欄位，另列 `pending_adoption_evidence` 並計入待驗。 |

**中止後恢復。** 保留原批的 `batch.json`、`attempts.csv`、`scenes.jsonl`、執行日誌及資料集。先執行對帳並回讀已寫入的 episode。若有待確認寫入、已開始但未結束的嘗試或索引缺口，另存一份證據再排查。要繼續診斷時，使用新的 `run_id` 及資料集 ID 開批。原資料集的 `--resume` 需要依 [驗收矩陣](entry-level/validation-matrix.md#2-us1-每次示範嘗試可追溯t007-至-t014) 另做追加驗收。

本追蹤開關限 `generate.py` 的積木入盒 LeRobot 錄製。HDF5、手動遙操作與真值標籤蒐集各有自己的流程。

## 3. Record with keyboard teleoperation

**Required** when keyboard teleoperation is used.

```bash
python scripts/teleop.py \
    --task HCIS-CupStacking-SingleArm-v0 \
    --teleop_device keyboard \
    --device cuda --enable_cameras \
    --record --use_lerobot_recorder \
    --lerobot_dataset_repo_id ${HF_USER}/cup-stacking-teleop \
    --num_demos 20
```

| Option | Meaning |
|---|---|
| `--num_demos` | Stop after this many saved episodes; `0` (default) runs until Ctrl+C. |
| `--sensitivity` | Scale of the motion per key press (default 1.0). |
| `--record`, `--use_lerobot_recorder`, `--lerobot_dataset_repo_id`, `--resume`, `--seed` | As for the state machine. Recording needs `--num_envs 1` (the default): one operator drives one robot. |

The keys move a target pose for the hand; an inverse kinematics solver turns
it into joint targets. The script prints the key table at start, and the
Isaac Sim window needs the keyboard focus.

| Key | Action |
|---|---|
| B | Start control; recording of the episode starts here |
| W / S, A / D, J / K | Move the hand in +x / −x, +y / −y, +z / −z |
| H / L, U / I, Q / E | Roll, pitch, yaw (− / +) |
| C / M | Open / close the gripper |
| N | Save the episode and reset |
| R | Discard the episode and reset |

The script does not apply the task's success check: the operator presses **N**
only when the task is solved as defined in [section 1](#1-the-two-methods),
and **R** otherwise. After every reset, **B** starts control again.
Ctrl+C in the terminal ends the session and closes the dataset.

## 4. Adjusting the collection

**Required**

The collection can be adjusted to target the data needed, for example:

- the state machine's constants at the top of
  `packages/simulator/src/simulator/datagen/state_machine/<task>.py`
  (approach and lift heights, phase durations, grasp offsets, random jitter,
  success ranges);
- the task configuration: object randomization ranges, object start
  positions, or a stricter success check;
- the light ranges: `intensity_range` and `color_temperature_range` of the
  `randomize_light_conditions("rect_light", ...)` event in the task
  configuration (recording: intensity 4500–5500 and 5300–5900 K; the
  evaluation files use 2500–8000 and 3000–6500 K);
- how often the task text refers to the objects by color: `reference_weights`
  in the task configuration, for example `{"name": 0.5, "color": 0.5}`
  (recording: `{"name": 0.99, "color": 0.01}`; the evaluation files use
  `{"name": 0.5, "color": 0.5}`). One form is drawn per episode and used for
  every object. The phrases themselves are in `object_references`. Only the
  words change: the objects are never recolored;
- the teleoperation `--sensitivity`.

Rollout never uses the recording configuration. It builds the environment
from the evaluation file in `eval/`, and the final evaluation uses a private
evaluation configuration. A change therefore affects only the data, and it
should stay compatible with rollout in two ways.

**The rollout contract is best left unchanged.** These settings define what the
policy receives and sends
([Rollout §4](rollout.md#4-policy-input-and-output-contract)). Other keys or
shapes (cameras, action size) stop a policy from running in rollout; other
values of the remaining settings (control rate, gains, camera pose) usually
run, but the policy may perform much worse:

| Setting | Value | Defined in |
|---|---|---|
| Robot | Franka Panda, same joints and gripper | template |
| Action space | `use_joint_position_actions()`: 7 absolute joint targets + 1 gripper command, stiffness 80, damping 4 | template |
| Control rate | `decimation = 1` (set by the template) with Isaac Lab's default `sim.dt = 1/60`, one action per `env.step()` | template |
| Cameras | exactly `front` and `wrist`, RGB, 640×480 | template (`front` pose per task) |
| Frame builder | `build_lerobot_frame`, unchanged keys and shapes | template |

"Template" is
[`single_arm_franka_cfg.py`](../packages/simulator/src/simulator/tasks/template/single_arm_franka_cfg.py).

**Other differences from the evaluation environment are deliberate.** Each one
is a distribution shift that the policy has to bridge. The task configuration
is compared with `eval/<task>_eval.py` for object start positions and
randomization ranges, light ranges, reference weights, robot start pose, `front` camera pose, success
check, and episode length. A wider randomization range than the evaluation
file usually helps, because the private evaluation uses other positions; a
narrower range, a moved camera, or a different robot start pose usually hurts.

## 5. The recorder and the dataset

**Background**

`--use_lerobot_recorder` attaches the repository's `LeRobotRecorderManager`
([`lerobot_recorder.py`](../packages/simulator/src/simulator/utils/lerobot_recorder.py)),
which writes the LeRobot v3 dataset. Without it, `--record` writes an HDF5
file that cannot be trained on or verified. The recorder extends LeIsaac's
recorder by the columns that [data verification](data_verification.md) reads:
the object positions, the lighting, and the object colors, and it writes each
episode's own task text.

Behavior that affects recording:

- One frame is written per `env.step()` at `fps = 60`. Camera images refresh at
  30 Hz, so each image appears on two consecutive frames.
- The first 5 steps after every reset are skipped, so that no image of the
  previous scene is recorded.
- An episode is written at the next reset if it is marked successful, and
  dropped otherwise. Every environment is recorded into its own buffer, and
  episodes are numbered in the order they are written.
- The dataset goes to `datasets/${HF_USER}/<repo_name>`. If that folder
  already exists, recording stops with `FileExistsError`; `--resume` appends to
  it instead, with the same task and `fps`. Copying the folder first protects
  the existing episodes from a failed session.
- The dataset is closed when the script ends, including after Ctrl+C. A
  process killed with `kill -9` leaves a dataset that cannot be loaded.

Columns written in addition to the
[rollout features](rollout.md#4-policy-input-and-output-contract)
(`observation.state`, `observation.images.front`,
`observation.images.wrist`, `action`):

| Column | Shape / type | Content |
|---|---|---|
| `object_position.<name>` | `(3,)` float32, `x, y, z` | Position of every object in the configuration's `tracked_object_names`, relative to the environment origin, in metres. Fixed objects (`plate`, `storage_box`, listed in `fixed_object_names`) get no column. Axis Object Poses. |
| `lighting.rect_light` | `(2,)` float32, `intensity, color_temperature` | The scene light's USD `inputs:intensity` and `inputs:colorTemperature` in kelvin (6500 K when the light does not use its color temperature). One column per light in `recorded_light_names`. Axis Image Augmentations. |
| `object_color.<name>` | `(3,)` float32, `r, g, b` | Diffuse color of the material bound to the object (OmniPBR `inputs:diffuse_color_constant`), for every object in `object_references`. It shows that the object itself never changes. Axis Object Properties. |
| `task_index` | int64 | Number of the episode's task text. Each episode gets its own text, in the reference form drawn for it; the distinct texts are stored once in `meta/tasks.parquet`, and LeRobot returns the text as `task` when the dataset is loaded. Axis Object Properties. Language-conditioned policies (for example pi0 or SmolVLA) use it as their instruction; Diffusion Policy and ACT ignore it. |

The `lighting.*` and `object_color.*` values are read from the scene at every
frame; the other columns come from the recorded step. How the verifier reads
each column is described on the axis pages:
[Object Poses](object_pose.md), [Image Augmentations](image_augmentation.md),
[Object Properties](object_property.md).

## 6. Troubleshooting

**Background**

| Symptom | Cause | Fix |
|---|---|---|
| `FileExistsError` at start | The dataset folder already exists | Choose a new `--lerobot_dataset_repo_id`, delete the old folder, or use `--resume` |
| `PermissionError` under `datasets/` | The folder was created by the container as root | Exit the container, or run `make fix-perms` |
| `LeRobot not found. Using GenericDataRecorder.` followed by an `AttributeError` | LeRobot cannot be imported in the simulator environment | Reinstall it with `make install-sim`, or rebuild the container image |
| `ERROR_INCOMPATIBLE_DRIVER`, `Failed to create any GPU devices`, or `libGLU.so.1` missing at start (new cloud VM) | The host lacks the Vulkan/OpenGL libraries or the NVIDIA EGL vendor file | `bash scripts/setup_brev_host.sh` ([Getting Started §3.4](getting_started.md#34-launch-the-simulator)) |
| Stops after the `pink_cup` mass warning, one CPU core at 100%, no error; Kit log has `omni.physx handle on CUDA lib is (nil)` or `GPU solver pipeline failed` | The `libcuda.so` link is missing, so PhysX runs on the CPU | `bash scripts/setup_brev_host.sh`, then start again |
| Dataset will not load / Parquet footer error | The script was killed before it closed the dataset | Stop with Ctrl+C; record a corrupted dataset again under a new id |
| Missing `object_position.*`, `lighting.*` or `object_color.*` columns | Recorded without `--use_lerobot_recorder`, or the task does not list the light in `recorded_light_names` or the object in `object_references` | Record again with the option and the lists set |
| Camera errors or missing images | Started without `--enable_cameras` | Add the option |
| Most state-machine attempts fail | Changed task settings or state-machine constants | Watch a run with the GUI and without `--record`; compare the failing phase with the constants |
| Keyboard does nothing | The window has no focus, the script runs `--headless`, or **B** was not pressed after a reset | Click the Isaac Sim window, run with the GUI, and press **B** |
| Ctrl+C has no effect | The script hangs after an error | Stop it from another terminal: `pkill -9 -f scripts/teleop.py` (or `generate.py`) |
