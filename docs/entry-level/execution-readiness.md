# 本機執行就緒度盤點（T001）

**結論。** 依 [AGENTS.md](../../AGENTS.md)、[Getting Started](../getting_started.md)、[pyproject.toml](../../pyproject.toml) 與 [requirements-sim.txt](../../requirements-sim.txt) 核對，本機（Windows 11 + RTX 5070 Ti Laptop，顯存 `12,227 MiB`）**不完全符合官方環境要求**：`C:\physical-ai26-course-project` 下 15 個工作目錄皆無官方一般環境 `.venv` 與 Linux 模擬環境 `.venv-sim`，目前無法執行 `Makefile` 目標、`scripts/store.py` 資料驗證及依賴 `rdflib` 的測試，且 12 GB 顯存低於官方原文要求的 16 GB。模擬端已有 Windows 適配環境 `C:\physical-ai26-course-project\sim51`（Python 3.11.0、PyTorch 2.7.0+cu128、Isaac Sim 5.1.0.0、LeRobot 0.4.4）與輔助環境 `.venv-blocks-checks`，**可用於離線開發與小批診斷，但尚未通過整體流程就緒驗證**。

- **基準**：2026-12-22，分支 `docs/il-readiness`（`HEAD 16aa6cc`，`git status`、GPU 型號與驅動均已核對）。對應任務見 [tasks.md](tasks.md)（T001）與 [KamiTing 清單](progress/physical-ai-tasks-kamiting.md)。
- **證據邊界**：僅做唯讀查驗，未改環境、未重跑模擬器或訓練。以下區分**2026-12-22 實測／複驗**、**舊證據（2026-12-18 與 PR 紀錄）**及**未驗證**；「缺少」陳述僅限受測 shell PATH、三個受測 Python 環境與 15 個工作目錄，不推論其他未掃描位置。

## 1　官方要求與受測本機現況

| 項目 | 官方要求或預設（來源／單位／可否調整） | 本組用途與驗證方式 | 受測環境現況（實測／複驗／舊證據／未驗證） |
|---|---|---|---|
| 作業系統 | Linux x86_64、Ubuntu ≥ 22.04（glibc ≥ 2.35），[Getting Started §3.1](../getting_started.md#31-requirements)（版本；官方要求） | 本機優先開發與小批驗證，大算力再移雲端（[AGENTS.md](../../AGENTS.md)） | **實測**：`Windows NT 10.0.26300.0`（Windows 11 64-bit）。Linux 安裝腳本（[install_sim_host.sh](../../scripts/install_sim_host.sh)）與 Docker 流程不可直接執行。WSL 狀態**未驗證**。 |
| GPU 與顯存 | NVIDIA RTX（具 RT Cores）、顯存 **≥ 16 GB**、驅動 ≥ 570，[Getting Started §3.1](../getting_started.md#31-requirements)（GB、驅動版號；官方要求） | 模擬渲染、小批重播與訓練試跑；以 `nvidia-smi` 與 `torch.cuda` 驗證 | **實測**：`NVIDIA GeForce RTX 5070 Ti Laptop GPU`（Compute Capability `12.0`）、驅動 `610.47`（達標）、總顯存 **`12,227 MiB`（`11.94 GiB`，未達官方 16 GB 要求）**，實測可用 `9,952 MiB`；`torch.cuda` 基礎計算通過。 |
| 磁碟與記憶體 | 模擬環境預留約 40 GB 磁碟空間，[Getting Started §3.1](../getting_started.md#31-requirements)（GB；官方估算） | 保存環境、資料與輸出；以 PowerShell 除以 `1GB`（換算單位 `GiB`）及 `psutil` 驗證 | **實測**：`C:\` 可用 `1,326.11 / 1,833.50 GiB`、`D:\` 可用 `561.41 / 953.85 GiB`（達標）；RAM `31.21 GiB`（可用 `17.94 GiB`），16 實體／32 邏輯核心。 |
| Python | `3.11`（[`.python-version`](../../.python-version)）；一般 `>=3.10,<3.12`（[pyproject.toml](../../pyproject.toml)）；模擬 `>=3.11`（[packages/simulator/pyproject.toml](../../packages/simulator/pyproject.toml)）（版本；鎖定） | 兩環境對齊 Python 3.11；以 `python -B` 實測 | **實測**：受測三個環境（`sim51`、`.venv-blocks-checks`、系統 `Python311`）皆為 `3.11.0 (AMD64)`。 |
| 一般環境與 LeRobot | `.venv` 依 [pyproject.toml](../../pyproject.toml)／[uv.lock](../../uv.lock) 鎖定 `lerobot==0.4.4`、`data-verification`（`rdflib>=7.1`、`pyshacl>=0.30`）、`torch==2.7.0`、`torchcodec==0.5`、`dev`（`pytest`、`ruff`）；另需 `uv`、`ffmpeg`（[Getting Started §3.2](../getting_started.md#32-install-the-general-environment)） | 跑 `scripts/store.py`、資料檢視、離線測試與 `lerobot-train`；以套件查詢、CLI 與 `pytest` 驗證 | **實測**：15/15 工作目錄皆無 `.venv`。受測三個 Python 環境皆缺 `data-verification`、`rdflib`、`pyshacl`、`ruff`、`torchcodec`；受測 PATH 缺 `make`、`ffmpeg`、`docker`、`uv`（`sim51\Scripts\uv.exe` 為 `0.14.0`、`imageio-ffmpeg 0.6.0` 附帶 ffmpeg）。`sim51` 具 `lerobot==0.4.4`，因缺 `torchcodec` 退回 `pyav`，`lerobot-train --help` exit `0`，實際訓練**未驗證**。 |
| Isaac Sim | `isaacsim==5.1.0.0` 全套擴充（[requirements-sim.txt](../../requirements-sim.txt)）（版本；鎖定） | 物理接觸、雙相機渲染、錄製與 Rollout；以 metadata 查詢與舊啟動紀錄核對 | **實測**：`sim51` 已裝 25/25 個 `isaacsim*==5.1.0.0`（本次未啟動 `SimulationApp`）。**舊證據**：2026-12-18 以 D3D12 + 關閉 multi-GPU 成功啟動；預設 Vulkan 曾崩潰。 |
| Isaac Lab 與 LeIsaac | `dependencies/IsaacLab` 子模組（[`.gitmodules`](../../.gitmodules)）；`leisaac` 鎖定 `24d3bcd`（[packages/simulator/pyproject.toml](../../packages/simulator/pyproject.toml)）（版本；鎖定） | 提供環境、錄製器與幾何工具；以 `git rev-parse HEAD`、檔內版號與 `PYTHONPATH` 輕量匯入驗證 | **實測／複驗**：當前工作樹 `il-readiness\dependencies\IsaacLab` 未初始化（空目錄），**不可直接載入**。`repo\dependencies\IsaacLab` 複驗為 `4df6560`（乾淨，`VERSION = 2.3.2`、`isaaclab` 擴充 `0.54.3`）；`sim51\leisaac` 複驗為 `24d3bcd`（乾淨、`0.4.0`）。兩者與 `simulator` 皆未 pip 安裝，須靠額外路徑載入。 |

## 2　已確認版本、路徑需求與 Windows 啟動來源風險

### 2.1　受測 Python 環境關鍵版本（2026-12-22 實測）

受測路徑：`C:\physical-ai26-course-project\sim51`（257 套件）、`C:\physical-ai26-course-project\.venv-blocks-checks`（19 套件）、系統 `C:\Users\tingt\AppData\Local\Programs\Python\Python311`（30 套件，無 `torch`/`lerobot`/`isaacsim`/`data-verification`）。

| 套件／項目 | 一般目標（[pyproject.toml](../../pyproject.toml)／[uv.lock](../../uv.lock)） | 模擬目標（[requirements-sim.txt](../../requirements-sim.txt)） | `sim51` 實測 | `.venv-blocks-checks` 實測 |
|---|---|---|---|---|
| Python | `3.11`（`>=3.10,<3.12`） | `3.11`（`>=3.11`） | `3.11.0` | `3.11.0` |
| `torch`／CUDA | `2.7.0` | `2.7.0+cu128` | `2.7.0+cu128`（CUDA `12.8` 可用，`sm_120`） | `2.7.0+cpu`（CUDA 不可用） |
| `torchvision` | `0.22.0` | `0.22.0+cu128` | `0.22.0+cu128` | 未安裝 |
| `numpy`／`pyarrow`／`pandas` | `2.2.6` 或 `2.4.4`／`24.0.0`／`2.3.3` 或 `3.0.2` | `1.26.0`／`21.0.0`／`3.0.6` | `1.26.0`／`21.0.0`／`3.0.6` | `2.2.6`／未裝／未裝 |
| `lerobot`／`av` | `0.4.4`／`15.1.0` | `0.4.4`／`15.1.0` | `0.4.4`／`15.1.0`（預設解碼 `pyav`） | 未安裝 |
| `torchcodec` | `0.5` | `0.10.0` | 未安裝 | 未安裝 |
| `isaacsim*` | 不適用 | `5.1.0.0` | `5.1.0.0`（25/25 套件一致） | 未安裝 |
| `h5py` | 未列 | `3.16.0` | **`3.15.1`**（與清單不同；`sim51\compat\h5py` 存同版） | 未安裝 |
| `data-verification`／`rdflib`／`pyshacl` | `0.1.0`／`7.6.0`／`0.40.1` | 不適用 | 未安裝 | 未安裝 |
| `pytest`／`ruff`／`usd-core` | `9.0.3`／`0.15.12`／未列 | `9.1.1`／未列／未列 | `9.1.1`／未安裝／未安裝 | `9.2.0`／未安裝／`26.11` |

- **`sim51` 依賴檢查實測**：`python -B -m pip check` 退出碼 `1`，回報 7 項版本約束不符（與 `sim51\dependency-check.txt` 相同）：`fastapi 0.115.7` vs `starlette 0.49.1`、`isaacsim-core 5.1.0.0` vs `packaging 24.2`、`isaacsim-kernel 5.1.0.0` vs `click 8.5.0`/`psutil 7.2.2`/`typing-extensions 4.16.0`、`lerobot 0.4.4` vs `deepdiff 9.1.0`、`rerun-sdk 0.26.2` vs `numpy 1.26.0`（此 7 個已裝版本皆與官方 `requirements-sim.txt` 一致）。
- **額外策略依賴缺口（`sim51` 實測）**：`peft`、`timm`、`dm-tree`、`decord`、`num2words`、`flash-attn`（官方鎖定僅提供 Linux x86_64 wheel）皆未安裝。

### 2.2　Isaac Lab／LeIsaac 來源版本與需額外路徑之匯入

- **版本複驗（2026-12-22 複驗確認）**：`C:\physical-ai26-course-project\repo\dependencies\IsaacLab` 的 `git rev-parse HEAD` 為 **`4df6560`** 且工作樹乾淨（`VERSION = 2.3.2`、`extension.toml` 版號 `0.54.3`）；`C:\physical-ai26-course-project\sim51\leisaac` 的 `git rev-parse HEAD` 為 **`24d3bcd`** 且工作樹乾淨（`pyproject.toml` 版號 `0.4.0`），兩者均符合鎖定版本。`C:\physical-ai26-course-project\il-readiness\dependencies\IsaacLab` 未初始化（14/15 個 worktree 皆為空），不可直接從當前工作樹載入。
- **需顯式指定路徑的模組**（`sim51` 均未 pip 安裝，不設路徑無法匯入）：
  - `isaaclab`（及 `isaaclab_assets`、`isaaclab_contrib`、`isaaclab_mimic`、`isaaclab_rl`、`isaaclab_tasks`）：須將 `repo\dependencies\IsaacLab\source\<pkg>` 加入 `PYTHONPATH`；加入後實測 `import isaaclab` 通過（`0.54.3`）。`tests/test_toy_blocks_success.py` 須設 `ISAACLAB_ROOT=C:\physical-ai26-course-project\repo\dependencies\IsaacLab`。
  - `simulator`：須將 `<worktree>\packages\simulator\src`（`0.3.0`）加入 `PYTHONPATH`；加入後實測 `import simulator` 通過。
  - `leisaac`：須將 `sim51\leisaac\source\leisaac` 加入 `PYTHONPATH`（完整匯入依賴模擬器執行期，本次未驗證）。
  - `data_verification`：即使將 `il-readiness\packages\data_verification\src` 加入 `PYTHONPATH`，在 `sim51` 仍因缺 `rdflib` 匯入失敗。

### 2.3　Windows 啟動器來源差異與版本風險（`sim51\run_blocks.py`，不修改）

依 2026-12-22 複驗核對 `C:\physical-ai26-course-project\sim51\run_blocks.py` 第 22–30、45–55 行，其預設映射的程式來源如下：

| 啟動模式 | 對應來源目錄 | 2026-12-22 複驗版本狀態 | 與整合分支 `il-readiness`（`16aa6cc`）差異 |
|---|---|---|---|
| `baseline` | `C:\physical-ai26-course-project\repo` | `eaf6381` | **不使用 `16aa6cc`** |
| `audit` | `C:\physical-ai26-course-project\issue-2-success` | `85a3c3b` + 未提交變更 | **不使用 `16aa6cc`** |
| `compound`、`original-probe` | `C:\physical-ai26-course-project\issue-3-collision` | `85a3c3b` + 未提交變更 | **不使用 `16aa6cc`**；另傳入之 `--bridge_probe`（第 54–55 行）在 `16aa6cc` 不存在 |

- **風險**：直接透過 `sim51\run_blocks.py` 執行任何模式都不會載入 `il-readiness`（`16aa6cc`），而會靜默執行舊提交或含未提交變更的舊 worktree；若將 `--bridge_probe` 沿用到 `16aa6cc` 的 `scripts/datagen/generate.py` 則會因無此參數而失敗。本任務**不修改**該啟動器。
- **實際程式版本核對方法**：執行 `16aa6cc` 相關模擬前，應直接呼叫目標工作樹的腳本並顯式設定 `PYTHONPATH` 指向目標 `<worktree>\packages\simulator\src`，同時先跑 `git -C <target_worktree> rev-parse --short HEAD` 與 `git -C <target_worktree> status -sb`，確認載入版本與乾淨狀態。

## 3　無法執行項目與實際測試結果（受測環境範圍）

- **`Makefile` 目標（`make install-gen`、`make install-sim`、`make launch-gen`、`make launch-sim`、`make test`、`make build-isaaclab`）**：受測 PATH 無 `make`、`docker`、`uv`、`ffmpeg`，且腳本針對 Linux；目前無法直接執行（即使日後補齊部分 Python 套件，缺少 `make` 仍無法直接跑 `make test`）。
- **資料驗證入口（[scripts/store.py](../../scripts/store.py)）**：於 `sim51` 帶 `PYTHONPATH=...\packages\data_verification\src` 執行 `scripts/store.py --help` 失敗（exit `1`，`ModuleNotFoundError: No module named 'rdflib'`）。
- **離線 `pytest` 實測與複驗**（於 `il-readiness`，以 `PYTHONDONTWRITEBYTECODE=1`、`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`、`-B -m pytest -p no:cacheprovider -q` 直接呼叫 `pytest`，2026-12-22 複驗並加 `-X utf8`）：

| 測試檔 | 屬 `Makefile` `test` | `sim51`（帶 `PYTHONPATH`＋`ISAACLAB_ROOT`） | `.venv-blocks-checks` | 備註 |
|---|---|---|---|---|
| `tests/test_toy_blocks_success.py` | 否（專項 7/13） | **6 passed**（exit `0`） | **6 passed**（exit `0`） | 須設 `ISAACLAB_ROOT` 指向 `repo\dependencies\IsaacLab` |
| `tests/test_toy_blocks_damping.py` | 否（專項 7/13） | **1 passed**（exit `0`） | 未重測 | 通過 |
| `tests/test_bridge_collision.py` | 否（專項 6/13） | **1 skipped**（exit `5`：`No module named 'pxr'`） | **6 passed**（exit `0`） | 依賴 `usd-core`（`pxr.Usd`） |
| `tests/test_external_task_resolver.py` | 是（其餘補測） | **15 passed**（exit `0`） | 未重測 | 通過 |
| `tests/test_rollout_wiring.py` | 是（其餘補測） | **6 passed**（exit `0`） | 未重測 | 通過 |
| `tests/test_episode_buffers.py` | 是（其餘補測） | **結果不一致**（詳見下方說明） | 未測（無 `lerobot`） | **不計入穩定通過**，不斷言原因或已修復 |
| `tests/test_object_position_coverage.py` | 是 | **失敗**（exit `2`：`No module named 'rdflib'`） | 未測（無 `rdflib`） | 收錄失敗；另見 §4 Windows CSV 歷史異常 |
| `tests/test_rollout_comparison.py` | 是 | **失敗**（exit `2`：`No module named 'rdflib'`） | 未測（無 `rdflib`） | 收錄失敗 |
| `tests/test_image_augmentation_and_object_property.py` | 是 | **失敗**（exit `2`：`No module named 'rdflib'`） | 未測（無 `rdflib`） | 收錄失敗 |
| `tests/test_figures.py`、`tests/test_render.py` | 否 | **受阻**（匯入 `data_verification` 與上述測試） | 未測 | 同受 `rdflib` 缺失阻擋 |

- **`tests/test_episode_buffers.py` 多次結果不一致**：初測在 `sim51` 斷言顯示 `2 passed, 1 warning`，但行程非零退出 `-1073741816`（`0xC0000008`）；2026-12-22 複驗於受限執行環境超過兩分鐘無輸出而人工停止，改以一般權限獨立程序（`sim51`、`HF_HUB_OFFLINE=1`、`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`）執行 `-vv -s` 及 `-q` 兩次均 **exit `0`**（`-q` 顯示 `2 passed, 1 warning`）。因跨執行環境表現不一致，目前不計入穩定通過，亦不斷言原因或已修復。
- **LeRobot CLI 實測**：`sim51\Scripts\lerobot-train.exe --help`、`lerobot-dataset-viz.exe --help` 與 `hf.exe version`（`0.35.3`）皆 exit `0`（缺 `torchcodec` 印出退回 `pyav` 警告）；僅驗 CLI 啟動，未驗證實際訓練或解碼穩定性。

## 4　舊證據、歷史異常與未驗證項目

- **2026-12-18 本機模擬舊證據（本次未重跑）**：
  - 啟動後端：`sim51\runs\20261218-200649-startup\output.log` 記錄預設 Vulkan 於 `rtx.scenedb.plugin.dll` 崩潰（主機含內顯 `AMD Radeon(TM) 610M`）；`20261218-200757-startup` 改帶 `--/app/vulkan=false --d3d12` 與關閉 multi-GPU 後於約 11.5 秒印出 `SIM_READY 5.1.0.0 0.54.3 2.7.0+cu128 NVIDIA GeForce RTX 5070 Ti Laptop GPU`（顯存峰值 `2,883 MiB`）。
  - 單環境雙相機與診斷：`sim51\README-zh-TW.md` 記錄單環境雙相機 1 回合試跑整卡顯存峰值 `8,647 MiB`（原版，`8,647 / 12,227 = 70.7%`）與 `8,161 MiB`（八段，`8,161 / 12,227 = 66.7%`）；另有 [toy-blocks-success.md](toy-blocks-success.md)（單環境 2,425 幀與兩環境短測 LeRobot v3 寫入／PyAV 回讀）及 [bridge-collision.md](bridge-collision.md)、[damping-replay.md](damping-replay.md)、[rmpflow-wall-test.md](rmpflow-wall-test.md)（D3D12 無相機診斷，Windows 必帶 `--kit_args="--/app/vulkan=false --d3d12 --/renderer/multiGpu/enabled=false"`）。上述紀錄僅證明該批單環境與無相機條件當時可跑完；12 GB 顯存低於官方 16 GB 要求，且當前分支 `16aa6cc` 尚未重跑。
- **Windows CSV 基準歷史異常（PR #15、PR #16 內文）**：在基準 `8d35ebf` 上，`tests/test_object_position_coverage.py::test_command_line_end_to_end` 於 Windows 曾出現 CSV 多出空白行之異常。2026-12-22 於 `16aa6cc` 重驗仍因缺 `rdflib` 無法執行，不能判定已修復。
- **本次未驗證項目**：`16aa6cc` 實際啟動 Isaac Sim / `generate.py` / `rollout.py`、`num_envs >= 2` 雙相機顯存上限、`lerobot-train` 實際訓練步進與顯存峰值、`leisaac` 執行期匯入、HF／W&B 登入與遠端資產下載、WSL2 可用性，以及在獨立一般環境重建後的完整測試結果。

## 5　唯讀核對指令

以下命令於 `C:\physical-ai26-course-project\il-readiness`（PowerShell 5.1）執行，不修改環境或寫入快取：

```powershell
# 1. GPU、驅動、顯存、磁碟（除以 PowerShell 1GB，單位為 GiB）與來源版本核對
nvidia-smi --query-gpu=name,driver_version,memory.total,memory.free,compute_cap --format=csv
[System.IO.DriveInfo]::GetDrives() | Where-Object IsReady | ForEach-Object { "{0} FreeGiB={1:N2} TotalGiB={2:N2}" -f $_.Name, ($_.AvailableFreeSpace/1GB), ($_.TotalSize/1GB) }
git -C 'C:\physical-ai26-course-project\il-readiness' rev-parse --short HEAD; git -C 'C:\physical-ai26-course-project\il-readiness' status -sb
git -C 'C:\physical-ai26-course-project\repo\dependencies\IsaacLab' rev-parse --short HEAD; git -C 'C:\physical-ai26-course-project\sim51\leisaac' rev-parse --short HEAD

# 2. sim51 核心版本、CUDA 與 pip check
$env:PYTHONDONTWRITEBYTECODE='1'
& 'C:\physical-ai26-course-project\sim51\Scripts\python.exe' -B -c "import sys, torch, importlib.metadata as md; print(sys.version); print({k: md.version(k) for k in ('torch','torchvision','numpy','lerobot','isaacsim','h5py','av','pytest','uv')}); print('cuda:', torch.cuda.is_available(), torch.version.cuda, torch.cuda.get_device_name(0))"; Write-Host "sim51_check_exit=$LASTEXITCODE"
& 'C:\physical-ai26-course-project\sim51\Scripts\python.exe' -B -m pip check; Write-Host "pip_check_exit=$LASTEXITCODE"

# 3. 額外路徑匯入、store.py 與 LeRobot CLI 檢查
$env:PYTHONPATH='C:\physical-ai26-course-project\repo\dependencies\IsaacLab\source\isaaclab;C:\physical-ai26-course-project\il-readiness\packages\simulator\src;C:\physical-ai26-course-project\il-readiness\packages\data_verification\src'
& 'C:\physical-ai26-course-project\sim51\Scripts\python.exe' -B -c "import isaaclab, simulator, lerobot; print('isaaclab:', isaaclab.__version__, 'lerobot:', lerobot.__version__)"; Write-Host "import_exit=$LASTEXITCODE"
& 'C:\physical-ai26-course-project\sim51\Scripts\python.exe' -B scripts/store.py --help; Write-Host "store_exit=$LASTEXITCODE"
& 'C:\physical-ai26-course-project\sim51\Scripts\lerobot-train.exe' --help > $null 2>&1; Write-Host "lerobot_train_exit=$LASTEXITCODE"

# 4. 專項離線回歸（13 項，2026-12-22 複驗 exit 0：sim51 7 項 + .venv-blocks-checks 6 項）
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
$env:ISAACLAB_ROOT='C:\physical-ai26-course-project\repo\dependencies\IsaacLab'
& 'C:\physical-ai26-course-project\sim51\Scripts\python.exe' -B -X utf8 -m pytest -p no:cacheprovider -q tests/test_toy_blocks_success.py tests/test_toy_blocks_damping.py; Write-Host "sim51_7_exit=$LASTEXITCODE"
& 'C:\physical-ai26-course-project\.venv-blocks-checks\Scripts\python.exe' -B -X utf8 -m pytest -p no:cacheprovider -q tests/test_bridge_collision.py; Write-Host "blocks_checks_6_exit=$LASTEXITCODE"

# 5. 其餘離線補測（分列；test_episode_buffers.py 結果不一致須獨立觀察）
& 'C:\physical-ai26-course-project\sim51\Scripts\python.exe' -B -X utf8 -m pytest -p no:cacheprovider -q tests/test_external_task_resolver.py tests/test_rollout_wiring.py; Write-Host "sim51_extra_21_exit=$LASTEXITCODE"
$env:HF_HUB_OFFLINE='1'
& 'C:\physical-ai26-course-project\sim51\Scripts\python.exe' -B -X utf8 -m pytest -p no:cacheprovider -q tests/test_episode_buffers.py; Write-Host "episode_buffers_exit=$LASTEXITCODE"
```

---

**後續節點**：本文件目前僅交付 T001；整合後回歸與文件總檢由 [tasks.md](tasks.md#phase-8polish-與跨故事交付) 的 T045 補記。
