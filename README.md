# physical-ai26-course-project — Robot Learning from Evaluation Feedback

## 小組專案｜積木入盒（Toy Blocks Collection）

**積木或收納盒換到沒見過的位置，機械手臂還能把三顆都放進去嗎？** 本組在 Entry Level 只用模仿學習（IL），讓學生模型從教師示範學習抓放。[位置實驗](docs/entry-level/position-sampling-proposal.md)以固定盒位為基準，分別改變積木、收納盒或兩者的初始 XY，固定起始高度、朝向、尺寸及外觀。碰撞後盒子移動時能否修正放置目標，另用[動態適應測試](docs/entry-level/experiment-protocol.md#收納盒資料對照)驗證。

[官方公開評測](eval/toy_blocks_collection_eval.py)以 60 秒內三顆積木的根節點同時進入指定範圍為成功。本組另在保留情境比較**成功率、完成時間與流暢度**。所有有效回合都納入成功率，只有雙方都成功且有量測的配對才比較時間與流暢度。詳見[實驗設計](docs/entry-level/experiment-protocol.md)。

### 分工與進度

[文件總覽](docs/README.md) · [依工作找文件](docs/entry-level/README.md#依工作找文件) · [雙人進度圖](docs/entry-level/progress/physical-ai-execution-plan.md#分工總覽與平行依賴圖) · [驗收細項](docs/entry-level/tasks.md) · [各項工作要解決的問題](docs/entry-level/progress/physical-ai-execution-explained.md) · [協作規則](AGENTS.md)

| 主責 | 工作 | 交接內容 |
|---|---|---|
| [WildPig2077](docs/entry-level/progress/physical-ai-tasks-wildpig2077.md) | 教師抓放策略、示範蒐集與位置覆蓋 | 先交成功示範、失敗紀錄和初始條件，再交付定版資料與切分 |
| [KamiTing](docs/entry-level/progress/physical-ai-tasks-kamiting.md) | 工程對齊、IL 學生訓練與自主評測 | 驗證八維動作重播、短訓練和量測方法，交付模型與配對評測結果 |

**A–D 可同步準備。** KamiTing 負責 A 工程對齊與 D 學生模型開發，WildPig2077 負責 B 資料蒐集系統與 C 教師最佳化。雙方先確認共用規格，再做 E 小批交接。教師可先試作，正式比較等八維重播、試訓與量測通過。

F 正式資料由雙方確認可讀後定版，接著做 G 學生訓練與最佳化、H 正式評測與交付。原 T 編號保留給驗收與查證。勾選以合併紀錄和驗收證據為準。

正式蒐集前，雙方依[逐次紀錄](docs/entry-level/attempt-record-contract.md)、[驗收矩陣](docs/entry-level/validation-matrix.md)和 [Ground Truth 規格](docs/entry-level/ground-truth-collection.md)確認要保存哪些真值及如何回讀。

### 環境與工程驗證

- **課程環境。** [安裝指南 §3.1](docs/getting_started.md#31-requirements)要求 Linux x86_64、NVIDIA RTX 顯卡、至少 16 GB 顯存與 570 以上驅動。一般環境與模擬環境的用途見下方 [Python environments](#python-environments)。
- **本組 Windows 實測。** RTX 5070 Ti Laptop（12 GB）曾完成單環境雙相機試錄。整合版 `16aa6cc` 通過 13 項積木離線測試，完整錄製、資料驗證與訓練流程仍待驗證。本機舊啟動器 `sim51/run_blocks.py` 會選用其他工作目錄，重跑前請核對實際載入版本。詳見 [T001 環境盤點](docs/entry-level/execution-readiness.md)與 [T002 整合矩陣](docs/entry-level/integration-matrix.md)。
- **查證實驗結果。** 先看[工程對齊規格](docs/entry-level/engineering-alignment.md)，再依問題查閱[入盒判定與資料保存](docs/entry-level/toy-blocks-success.md)、[橋形碰撞](docs/entry-level/bridge-collision.md)、[關節阻尼](docs/entry-level/damping-replay.md)或 [RMPflow 避牆測試](docs/entry-level/rmpflow-wall-test.md)。

## Course framework

This repository provides a simulation-based learning framework for robot manipulation, covering three pick-and-place tasks. It includes tools for recording demonstrations in Isaac Lab using a provided state machine or keyboard teleoperation, verifying collected datasets, training imitation-learning policies with LeRobot, and evaluating trained policies using a provided rollout script.

> **Platform:** Linux with an NVIDIA GPU. Simulation runs on the host in the
> simulator environment (`make install-sim`, `make launch-sim`), or optionally
> in a Docker container; training and data verification run in the general
> environment.

**Start here: [Getting Started](docs/getting_started.md).** It walks through
the whole pipeline (setup, recording, verification, training, evaluation, and
diagnosis) and links to the detailed guides below.

## Python environments

The two [uv](https://docs.astral.sh/uv/) environments keep Isaac Sim's dependencies
separate from training and verification. The [general environment](pyproject.toml)
uses NumPy 2.x from [uv.lock](uv.lock) and pins PyTorch 2.7.0. The
[simulator environment](requirements-sim.txt) pins NumPy 1.26.0 and the
CUDA 12.8 build of PyTorch 2.7.0 (`2.7.0+cu128`).

| | General environment | Simulator environment |
|---|---|---|
| Folder | `.venv` | `.venv-sim` (or the Isaac Lab container) |
| Created by | `make install-gen` | `make install-sim` |
| Activated by | `make launch-gen` (a new shell; `exit` leaves it), or `source .venv/bin/activate` | `make launch-sim` (a new shell; `exit` leaves it), or `source scripts/sim_env.sh` |
| Prompt starts with | `general` | `simulator` |
| Used for | `lerobot-train`, `lerobot-dataset-viz`, `scripts/store.py`, `hf`, `make test` | `scripts/datagen/generate.py`, `scripts/teleop.py`, `scripts/rollout.py`: everything that starts Isaac Sim |

`uv run` inside the simulator shell still uses the general environment, and
prints a harmless `VIRTUAL_ENV ... does not match` warning. Setup is described
in [Getting Started §3](docs/getting_started.md#3-step-0-set-up-the-machine).

## Pipeline

| Step | Runs in | Guide |
|---|---|---|
| 0. Set up the machine | General and simulator environment | [Getting Started §3](docs/getting_started.md#3-step-0-set-up-the-machine) |
| 1. Choose a task | – | [Getting Started §4](docs/getting_started.md#4-step-1-choose-a-task) |
| 2. Record demonstrations | Simulator environment | [Data Collection](docs/data_collection.md) |
| 3. Inspect and verify the dataset | General environment | [Dataset Visualizer](docs/lerobot_dataset_visualizer.md), [Data Verification](docs/data_verification.md) |
| 4. Train a policy | General environment | [LeRobot Training](docs/lerobot_training.md) |
| 5. Evaluate the policy | Simulator environment | [Rollout](docs/rollout.md) |
| 6. Diagnose and iterate | General environment | [Getting Started §9](docs/getting_started.md#9-step-6-diagnose-and-iterate) |

## Documentation

| Document | Content |
|---|---|
| [Getting Started](docs/getting_started.md) | End-to-end walkthrough, key terms, setup, repository layout |
| [Data Collection](docs/data_collection.md) | State machine, keyboard teleoperation, adjustable settings, recorder |
| [LeRobot Dataset Visualizer](docs/lerobot_dataset_visualizer.md) | Inspecting recorded episodes |
| [Data Verification](docs/data_verification.md) | The verification store and the three generalization axes: writing specs, verifying, comparing rollouts, querying with SPARQL |
| [Object Poses: Object Position](docs/object_pose.md) | Axis Object Poses: where the objects start |
| [Image Augmentations: Lighting](docs/image_augmentation.md) | Axis Image Augmentations: light intensity and color temperature |
| [Object Properties: Referencing Objects by Color](docs/object_property.md) | Axis Object Properties: how the task text names the objects |
| [LeRobot Training](docs/lerobot_training.md) | Training flags, multi-GPU, checkpoint layout |
| [Rollout](docs/rollout.md) | Rollout flags, eval files, policy input and output contract |
| [Adding a New Task](docs/adding_new_task.md) | Writing and registering a self-defined task |

## License

The physical-ai26-course-project team's original contributions are licensed under
the [MIT + NO CLAUDE License (MITNC-1.0)](LICENSE). Section 2 defines the
excluded parties and uses. Commercial use by other licensees is permitted
subject to the license terms.

The [HCIS-Lab course framework](https://github.com/WildPig2077/physical-ai26-course-project/tree/99327bfdbab576536b0250055b45ba6d5448d718)
retains its [MIT license](LICENSE-HCIS-Lab). In files derived from that
framework, MITNC-1.0 applies only to the team's original additions. Third-party
assets and dependencies retain their respective licenses.
