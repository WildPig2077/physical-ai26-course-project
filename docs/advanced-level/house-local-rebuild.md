# 紅頂小房子｜本機重建資料與環境驗證

[專案交接](../../HANDOFF.md) · [重現清單](reproducibility-checklist.md)

## 目的與資料來源

課程 §2.2、§6.4 要求自訂任務與可重現評估。本次從 `77dfe82` 接手，
歷史 55 筆 LeRobot 示範、VisualIL v4 權重與原始物理封包未在本機指定位置。
本組因此先驗證現有教師與資料錄製流程，使用新資料集名稱重新生成資料。
新資料與新權重須另報版本，不沿用歷史主表的分母或模型雜湊。

本機原始產物與分段進度保存在 `outputs/advanced/local-rebuild/PROGRESS.md`，
該目錄由 Git 忽略。後續每段須記錄指令、成功與失敗、保存筆數及尚待驗證事項。

## 2026-12-30：環境與幾何實測

本機為 RTX 5070 Ti，`nvidia-smi` 回報顯存 16,303 MiB。
WSL2 的 Torch 2.7.0+cu128 可以完成 CUDA 張量計算，但 Vulkan 列出的 Dozen
與 llvmpipe 裝置無法供 Isaac Sim 建立 RTX 渲染器。此路徑未通過模擬驗證。

改用既有 Windows 原生環境，Isaac Sim 5.1.0.0、Isaac Lab 0.54.3、
LeIsaac 0.4.0、LeRobot 0.4.4，使用 D3D12 並關閉 multi-GPU。
本次啟動器讀取目前工作分支的 `simulator`，保留既有 Windows 環境的依賴套件。

| 本組幾何實測案例（非策略成功率） | 結果 |
|---|---|
| 兩物分開放在桌面 | 不符合即時堆疊判定 |
| 置中堆疊 | 第 31 步首次連續達標，最後仍達標 |
| 名義偏移 22 mm 的負例 | 實測末端偏移 21.969 mm，未達標 |

物理步長為程式設定的 1/60 秒，使用原任務與成功條件。
公開[幾何摘要](evidence/local-rebuild-geometry.json)可回查各量測值。
原始 JSON 與兩張前視圖保存在 `outputs/advanced/local-rebuild/geometry-native/`。
這只驗證幾何與成功檢查，不代表教師、學生或側倒控制器已通過。

成功判定、起步、錄製順序、回讀、VisualIL 與資料隔離的六個測試檔共
198 項通過，指令如下：

```bash
.venv/bin/python -m pytest -q \
  tests/test_house_assembly_success.py tests/test_house_assembly_startup.py \
  tests/test_house_recording_order.py tests/test_house_replay_data.py \
  tests/test_house_visual_il.py tests/test_house_assembly_split_safety.py
```

## Windows 原生執行目前的 WSL 工作分支

USD 的相對引用在本次 UNC 路徑下無法解析 `Bridge.usd`，造成綠橋缺少剛體。
兩份 Bridge 資產的 SHA-256 與既有[碰撞紀錄](../entry-level/bridge-collision.md)相同。
僅 `pushd` 還不夠：`Path.resolve()` 會將映射磁碟再轉回 UNC。

[原生啟動器](../../scripts/diagnostics/run_windows_sim.py)保留映射後的資產根路徑，
不修改 USD。先在 Windows cmd.exe 用 `pushd` 映射專案，再用既有模擬器 Python
執行。請自行替換專案 UNC 路徑與 Python 路徑；下面為可調整的命令範例：

```bat
pushd "\\wsl.localhost\DISTRO\path\to\physical-ai26-course-project"
set "ACCEPT_EULA=Y"
set "OMNI_KIT_ACCEPT_EULA=YES"
set "PRIVACY_CONSENT=N"
"C:\path\to\sim-env\Scripts\python.exe" scripts\diagnostics\run_windows_sim.py scripts/diagnostics/verify_house_assembly_geometry.py --headless --enable_cameras --device cuda:0 --out outputs/advanced/new-geometry/report.json "--kit_args=--/app/vulkan=false --d3d12 --/renderer/multiGpu/enabled=false"
popd
```

映射須維持到程序結束，輸出目錄每次選新路徑。啟動器會列出 Python、來源、
資產根路徑與依賴版本，供回查。錄製前另外明確設定 `HF_LEROBOT_HOME`。

若 Isaac Lab 和 LeIsaac 透過 `PYTHONPATH` 從原始碼載入，套件管理器可能沒有安裝紀錄。
[啟動器](../../scripts/diagnostics/run_windows_sim.py)會從實際模組旁的
`config/extension.toml` 和 `pyproject.toml` 讀取版本，避免在啟動 Kit 前匯入擴充套件。
以原始碼版 Isaac Lab 0.54.3、LeIsaac 0.4.0 和 Windows 的 Isaac Sim 5.1.0.0
[複測](evidence/launcher-source-geometry.json)，置中時第 31 步通過，偏移 22 mm 時未達標。
這次驗證的是本機原始碼環境。上方 WSL 映射磁碟的結果由原執行者提供。

## 下一階段驗收

以一環境、一嘗試、seed 101 錄製的新批次已完成：嘗試 1 次、末段成功 1 次，
實際保存 1 回合 775 列。[回讀摘要](evidence/local-rebuild-pilot.json)確認
八維動作、九維關節狀態，夾爪在第 215、640 列切換。
兩支影片各 775 幀、640×480 RGB、60 fps，時間戳吻合；各有 387 組相鄰相同影格，
符合 30 Hz 相機影像在 60 fps 時間軸重複的行為。
既有開發／保留清單的 10 mm 近重複檢查為 0 筆。

首次錄製因 WSL 網路磁碟不支援 HDF5 鎖定而失敗，保留該次檔案與日誌。
第二次以全新資料集名稱、單一寫入程序設定 `HDF5_USE_FILE_LOCKING=FALSE` 完成。
此設定僅適用這次獨占寫入，不作為共用環境預設。

原命令[重播摘要](evidence/local-rebuild-pilot-replay.json)已完成 775 筆命令，
有效回合、末段成功與物理支撐均為 1/1。第 737 步首次達標（737/60 = 12.2833 秒），
末 30 步均有支撐，未量到後牆接觸。這是保存命令的重播，不是學生自主成績。

兩環境、seed 102、八次嘗試的新小批已完成：教師末段成功 **7/8**，
實際保存 **7 回合 × 775 列 = 5,425 列**。
[回讀摘要](evidence/local-rebuild-batch08.json)確認兩支影片各完整解碼 5,425 幀，
時間戳、索引與八維動作均通過，10 mm 近重複切分檢查為 0 筆。
第 4 次失敗只保留日誌，現有 Recorder 不保存失敗示範，尚無完整物理軌跡可判因。

八次是本次流程試驗的可調資料量，不是正式資料規模決議。
七筆[完整物理重播](evidence/local-rebuild-batch08-replay.json)已完成：
有效回合、末段成功與物理承重均為 **7/7**，各執行 775 筆保存命令。
每筆最後 30 步均有支撐，未量到後牆接觸。

## 新模型凍結與開發評測

用上述七筆回讀、重播合格的新示範擬合 VisualIL v4，未混入單筆 pilot，
也未使用評測結果訓練。這是新模型，不是歷史 55 筆資料的模型重現。
[擬合摘要](evidence/local-rebuild-v4-training.json)記錄 NumPy 2.4.4、資料與程式雜湊。

```bash
.venv/bin/python -B scripts/advanced/house_visual_il.py \
  --dataset outputs/advanced/local-rebuild/datasets/local/house_assembly_batch08_20261230 \
  --version 4 --out outputs/advanced/local-rebuild/vision/v4
```

權重位於 `outputs/advanced/local-rebuild/vision/v4/model.npz`，SHA-256 為
`8437a65b151e9adfd69d22da01d4994c4d0d5e87a1602eb85c7c054f07c528fc`。
載入版本與七筆起步解碼皆通過有限值、775×8 命令及二值夾爪檢查。

訓練內閉爪、放手的 FK 平面平均誤差分別為 1.1445、1.0873 mm。
每個事件的誤差為 `(1000 / 7) × Σ ||預測平面位置 − 示範 FK 平面位置||₂`，
分母是七回合，計算在解 IK 前。5,425 筆夾爪命令中不符列數為 0。
這些量只描述擬合，不是學生自主成功率。

凍結模型執行原 `dev_cases.json` 的完整 20 題自主開發評測，已完成並通過全影像稽核。
[逐題表](evidence/local-rebuild-v4-dev20.csv)與[稽核摘要](evidence/local-rebuild-v4-dev20-summary.json)
記錄 **20/20 成功、20/20 末段物理支撐通過**，無無效或缺漏回合，未量到後牆接觸。
完成時間中位數 12.2833 秒，各題時間以實際命令步數除以 60 Hz 計算。
共核對 14,760 張獨立 RGB 影像及 14,739 個有效命令步，模型與來源雜湊、相機時鐘均吻合。

| 本組固定開發擺位分類（來源：凍結 dev_cases.json） | 成功數／有效回合數（回合，不可回填歷史主表） |
|---|---:|
| 紅頂在綠橋右側 | 6/6 |
| 紅頂在綠橋左側 | 6/6 |
| 斜向組合 | 4/4 |
| 原取樣界線外 | 4/4 |

```bash
.venv/bin/python -B scripts/advanced/audit_house_visual_il.py \
  --model-dir outputs/advanced/local-rebuild/vision/v4 \
  --run-dir outputs/advanced/local-rebuild/dev-v4-20 \
  --out outputs/advanced/local-rebuild/dev-v4-20-audit.json
```

這批只有固定朝向的直立起步，屬既有固定開發案例，`rankable=False`。
不能從七筆與歷史 55 筆模型都完成這批案例，就推論兩者在其他情境等效。
正式保留集未執行，歷史 96 題側倒主表保持原紀錄。

## 新模型如何接到扶正實驗

原 `scripts.diagnostics.house_righting.rollout` 與 `audit` 僅接受歷史 v4 的固定雜湊。
本分支新增 `--model-sha256`，供新資料擬合出的 v4 明確指定預期雜湊。
執行與稽核兩端都必須指定同一完整值；未指定仍要求歷史凍結模型。
新執行在 `trial.json` 記錄 `expected_model_sha256`，與實際權重及呼叫者的預期值核對。
不能把新權重當作 legacy 歷史模型通過，來源清單及逐步命令稽核仍須吻合。
除一般 v4 格式外，扶正流程另要求 775 列，閉爪與放手在第 215、640 列，
避免將不同時序的 v4 接到使用固定列號的控制器。

新權重值取自上方 `training.json`。下列為後續定向實驗的命令範例，尚非已完成的實測：

```bash
python -m scripts.diagnostics.house_righting.rollout \
  --model-dir outputs/advanced/local-rebuild/vision/v4 \
  --model-sha256 8437a65b151e9adfd69d22da01d4994c4d0d5e87a1602eb85c7c054f07c528fc \
  --kind vision --raise-mm 3 --gate-trim --recovery --refined-handoff \
  --pilot-seed 9322 --indices 68 69 70 71 \
  --out-dir outputs/advanced/local-rebuild/new-side-pilot --headless --enable_cameras --device cuda:0
```

Windows 使用前述原生環境與 D3D12 參數。稽核用 `python -m scripts.diagnostics.house_righting.audit`，
同樣明確指定 `--model-sha256`，不會從執行資料自動信任一份新模型。
歷史結果仍依原交接使用對應的固定程式副本。

`tests/test_house_model_pin.py` 新增 17 項檢查，分別先驗出未支援新雜湊與未限制任務時序。
完成後與既有稽核、配對和扶正流程的九個測試檔合計 **114 項通過**。
本次實際的新權重也通過明確雜湊、v4 格式與 775／215／640 時序檢查。
