# Advanced 本機重建進度

審查入口：[PR #78（已送審）](https://github.com/WildPig2077/physical-ai26-course-project/pull/78)、[PR #79（草稿，抓取候選）](https://github.com/WildPig2077/physical-ai26-course-project/pull/79)。
最新已推送基準提交 `991c7a3`；候選程式 `0d841db`、已推送證據 `ceeea61`。原候選 `9059cf1` 與 +2 mm 版 `6e6bb25` 已保留固定副本。兩個 PR 尚未合併。

**目前停在可查驗交接點，沒有執行中或排隊中的實驗。** 使用者要求直接提交目前進度。

## 第 1 段：接手與環境盤點（已完成）

- 基準：`77dfe82b9584f84ce0dfc593f2bb7383b471e027`；工作分支 `feat/advanced-local-rebuild`。
- 本組目標：從現有教師重新錄製獨立小批，回讀驗證後訓練新的 VisualIL v4，再評估控制器。新資料不宣稱重現歷史 55 筆或 96 題分數。
- 課程依據：§2.2、§6.4；執行依據 `docs/advanced-level/reproducibility-checklist.md`。
- 本機 GPU：RTX 5070 Ti，16,303 MiB；一般沙箱無法存取 GPU，提升權限的 `nvidia-smi` 成功。
- `.venv` 有 NumPy、Torch、PyArrow、PyAV、pytest；`.venv-sim` 有 Isaac Sim、Isaac Lab、simulator、LeRobot、pytest。僅確認模組可定位，尚未確認模擬啟動。
- Isaac Lab 子模組：`4df6560e187f2cc66685b41b21b259f4485d0c22`。
- 指定位置缺少歷史訓練資料、v4 權重與物理封包；`outputs/` 原先只有 visual-explainer。
- Git 內統計已驗算：相反倒向兩者都承重 31/48 → 41/48；補推回查 401 筆、96 種擺位、301 種軌跡雜湊，2 筆建議觸發來自同一份物理軌跡。

## 第 2 段：離線回歸與模擬幾何驗證（已完成）

- 離線已完成：成功判定、起步、錄製順序、回讀、VisualIL、資料隔離共 **198 passed**，6.49 秒。完整輸出：`logs/offline-tests.log`。
- 指令：`.venv/bin/python -m pytest -q tests/test_house_assembly_success.py tests/test_house_assembly_startup.py tests/test_house_recording_order.py tests/test_house_replay_data.py tests/test_house_visual_il.py tests/test_house_assembly_split_safety.py`。
- Torch 2.7.0+cu128 / CUDA 12.8：實際 GPU 張量計算成功。
- WSL2 模擬啟動失敗：`logs/geometry.log` 顯示 `No device could be created`、`HydraEngine rtx failed creating scene renderer`。未生成幾何報告；已停止該次程序。
- `vulkaninfo --summary` 列出 Dozen 與 llvmpipe，未列出原生 NVIDIA Vulkan 驅動，詳見 `logs/vulkan-summary.log`。
- 找到既有 Windows 原生環境 `C:/physical-ai26-runtime/.venv-sim`，可定位 Isaac Sim、Isaac Lab、Torch、LeRobot，需由本次來源明確載入 simulator。
- 原生首次測試停滯並有 UNC 工作目錄訊息，已停止；以 Windows 工作目錄重新測試，日誌為 `logs/geometry-native-retry.log`。
- 當時尚未通過相機與物理驗證；後續完成情況見下方更新。

### 2026-12-30 00:04 更新

- Windows D3D12 + 保留映射磁碟的資產根路徑後，幾何測試成功，程序 exit 0。
- `geometry-native/report.json`：分開放置不算成屋；置中在第 31 步首次連續達標且結尾成功；22 mm 偏移（末端實測 21.969 mm）不達標。
- `geometry-native/table-front.png`、`stacked-front.png` 均已產生，已目視核對紅頂、綠橋與手臂。
- 資產雜湊與既有文件相同：Bridge.usd `a653965d2440…`；BridgeCompound.usda `447d11636898…`。
- 問題原因：`simulator.ASSETS_ROOT` 使用 `resolve()` 將映射路徑轉回 UNC，USD 不能解析 Bridge.usd 等相對引用。新增 `scripts/diagnostics/run_windows_sim.py` 明確載入本工作分支並保留映射資產路徑，未修改 USD。
- 本段已提交：`d6e2702`（`feat/advanced-local-rebuild`），包含啟動器、去識別幾何 JSON、說明與 HANDOFF 更新。

## 第 3 段：新教師小批錄製與回讀（已完成）

- 指令保存於 `run-native-record.cmd`，輸出 `logs/record-pilot.log`。
- 一環境、一嘗試、seed 101，明確啟用 record、雙相機、LeRobot Recorder。
- 首次在 HDF5 鎖定失敗，保留 `record-pilot/diagnostic.hdf5` 與 `logs/record-pilot.log`，未產生 LeRobot 資料。
- 單一寫入程序以 `HDF5_USE_FILE_LOCKING=FALSE` 重試，新資料集 `local/house_assembly_pilot02_20261230`，位於本目錄的 `datasets/`；日誌 `logs/record-pilot02.log`。
- 1 次嘗試、1 次末段成功、實際保存 1 回合，每回合 775 列。程序 exit 0。
- `pilot-audit/report.json` 已驗證 action 775×8、state 775×9、夾爪切換列 215 與 640。
- 兩支影片逐幀解碼，各 775 幀、640×480 RGB、60 fps，時間戳吻合；各有 387 組相鄰相同影格，符合 30 Hz 相機的重複影格。
- 與既有 dev/heldout 清單在 10 mm 近重複判準下 0 筆洩漏（僅此項檢查，不代表排除所有資料相似性）。
- 首末圖保存在 `pilot-audit/front-first.png`、`front-last.png`、`wrist-first.png`、`wrist-last.png`。
- 來源與資產雜湊保存在 `pilot-provenance.json`；資料與影片雜湊保存在稽核 JSON。

## 第 4 段：新示範逐列重播（已完成）

- 以 common 起步、seed 101 重播這筆新示範的全部 775 筆命令，雙相機開啟。
- 指令：`run-native-replay.cmd`；日誌：`logs/pilot-replay.log`；產物：`pilot-replay/`。
- 完成 775 筆命令，valid=1/1、末段成功=1/1、接觸支撐通過=1/1。
- 第 737 步首次連續達標（12.2833 秒），末 30 步持續承重，未量到後牆接觸。
- 起步角度誤差 0 rad，實測關節與保存狀態最大誤差約 0.0001641 rad。
- 稽核追蹤檔 `pilot-replay/ep000.npz`，SHA-256 `113ba4059bbe156e0825467883671d20e3f2cde4f958a1c56678b5efb29d72a5`。
- 第 3、4 段已提交並推送：`8c7735a`（`feat/advanced-local-rebuild`）。

## 第 5 段：八次嘗試小批與回讀（已完成）

- 這是新資料量的流程試驗，不是歷史 55 筆資料重現，也不是正式資料量決議。
- `num_demos=8` 計嘗試數、`num_envs=2`、seed 102，共預計 4 輪。實際保存筆數待回讀。
- 指令 `run-native-batch08.cmd`；日誌 `logs/record-batch08.log`；新資料集 `datasets/local/house_assembly_batch08_20261230/`。
- 下一步：逐幀回讀、切分稽核與小批重播；合格後擬合新 v4。
- 2026-12-30 00:30：程序 exit 0，實際保存 7 回合 × 775 列 = 5,425 列，教師末段成功 7/8。
- `batch08-audit/report.json` 完成雙影片逐幀解碼，各 5,425 幀、60 fps、640×480 RGB；各有 2,709 組相鄰相同影格。
- 七回合動作形狀 7×775×8，各自閉爪與放手切換均為第 215、640 列；frame_index、episode_index、時間戳、指令與燈光回讀通過。
- dev/heldout 10 mm 近重複檢查 7 回合、0 筆洩漏。
- 本段已提交並推送 `9c7aeaf`，更新 Draft PR #78。

## 第 6 段：七筆新示範物理重播（已完成）

- `run-native-batch08-replay.cmd`，common 起步、seed 102，逐筆執行所有保存命令；日誌 `logs/batch08-replay.log`。
- 產物 `batch08-replay/`。重播合格後才擬合新模型；不因教師當時成功就先視為可重現。
- 重播完整結束，7/7 有效、7/7 末段成功、7/7 物理承重通過，各 775 筆命令；每筆末 30 步均有支撐，未量到後牆接觸。

## 第 7 段：新 VisualIL v4 擬合（已完成）

- 只採用這七筆新示範，不混入先前單筆 pilot，也不使用評測輸出訓練。
- 指令：`.venv/bin/python -B scripts/advanced/house_visual_il.py --dataset outputs/advanced/local-rebuild/datasets/local/house_assembly_batch08_20261230 --version 4 --out outputs/advanced/local-rebuild/vision/v4`。
- 權重 `vision/v4/model.npz`；完整報告 `vision/v4/training.json`；日誌 `logs/train-v4.log`。
- SHA-256：`8437a65b151e9adfd69d22da01d4994c4d0d5e87a1602eb85c7c054f07c528fc`，與歷史 v4 分開命名和引用。
- NumPy 2.4.4，7 回合、5,425 列；訓練內 FK 平面擬合平均誤差：閉爪 1.1445 mm、放手 1.0873 mm，夾爪命令不符列數 0。這是解 IK 前的訓練擬合量，不是自主成績。
- 模型以 expected_version=4 成功載入；七筆起步各自可解出有限的 775×8 命令與合法二值夾爪。
- 第 6、7 段已提交並推送 `b39b3b8`，更新 Draft PR #78；未提交權重或原始軌跡。

## 第 8 段：固定 20 題開發自主評測與全影像稽核（已完成）

- 指令 `run-native-eval-v4.cmd`；日誌 `logs/eval-v4-20.log`；產物 `dev-v4-20/`。
- 使用既有凍結 dev_cases.json 全 20 題，不執行正式保留集；模型已凍結。
- 只用首張前視 RGB 和自己的起步關節產生抓放命令，支撐／真值僅作事後判讀。
- 完成後用 `audit_house_visual_il.py` 全影像稽核，再報自主成功與物理支撐。
- 中途前 5 題皆成功且末 30 步支撐通過；整批未完成，尚不能報整批成功率。
- 最終 20/20 有效，20/20 成功、20/20 末段物理支撐通過；無無效、缺漏或後牆接觸案例。
- 本段已提交並推送 `991c7a3`。PR #78 的資料、模型、20 題完整稽核與新權重側倒接線已完成驗收，已送審；不等待候選採用結論。
- 中位完成時間 12.2833 秒（各題實際命令步數 / 60），右側 6/6、左側 6/6、斜向 4/4、界外 4/4。
- `dev-v4-20-audit.json`：完整核對 14,760 張獨立 RGB、14,739 有效命令步，模型、來源、相機時鐘與接觸摘要皆吻合，runtime_identified=True。
- 稽核日誌 `logs/dev-v4-20-audit.log`；完整產物約 13 GiB，保留在本機。這是固定朝向的開發評測，不是側倒或正式保留集成績。

## 第 9 段：9322 四題側倒抓取配對（進行中）

- 已知開發擺位第 68–71 題，兩個位置／偏航家族、各含兩個倒向。
- 同一份新 v4 雜湊，修正版基準與抓取候選各一份來源副本，皆開啟 gate-trim、recovery、refined-handoff。
- 對照指令 `run-side-control-9322.cmd`，產物 `side-control-9322/`，日誌 `logs/side-control-9322.log`。
- 候選指令 `run-side-candidate-9322.cmd`，待對照完成後執行，產物與日誌另列。
- 需各自稽核，再比對介入前實際命令、物理量、早觸碰及末段承重；尚未有配對結論。
- 對照組已完成並通過稽核：4/4 扶正、3/4 執行抓放並成屋；第 70 題 `followup_plan_rejected`，停在第 440 步，其餘三題於 1,177 步達標。`logs/side-control-9322-audit.log` 稽核成功。
- 候選組已啟動，日誌 `logs/side-candidate-9322.log`，產物 `side-candidate-9322/`。
- 原候選已結束並通過完整逐題／影像／命令稽核：也是 3/4 成屋與承重，第 70 題滑脫失敗，不能採為成功示範。
- 第 70 題最高抬升 6.2722 mm，左右指最後觸頂 698／702 步，713–1080 步兩指互碰，共 368 步。對照／原候選詳查：`side-control-9322-details.json`、`side-candidate-9322-details.json`。
- 68、69、70 三對前 440 步命令與物理量完全相同；71 起步與命令不同。原成功三題未退步，但沒有補回第 70 題。
- 原候選固定副本：`.worktree/advanced-grasp-v1`，提交 `9059cf1`。之後稽核這份原候選封包須用該副本。

## 第 10 段：固定抓姿與閉爪時機，額外降爪 2 mm（進行中）

- 三個假設依序為抓得太淺、閉爪太晚、沿脊偏移滑出。先測高度，其他條件固定。
- 新選項 `--ridge-extra-drop-mm 2` 預設關閉，僅在 V1 首個合格降爪點選定後再降 2 mm；規劃與淨空不合格即拒絕，不換沿脊點。
- 同一個歷史失敗輸入的離線比較：沿脊仍 −19.5 mm，閉爪仍第 211 列，降爪 1.5 → 3.5 mm，橋／屋頂／桌面名義間隙 5.6293／8.8071／12.3603 mm，均通過原門檻。
- 程式與紀錄一致性檢查共 266 項通過，來源 `6e6bb25` 已提交並推送；原模型、物理參數不變。
- 單跑 9322 第 70 題，指令 `run-side-deeper-9322-70.cmd`；日誌 `logs/side-deeper-9322-70.log`；產物 `side-deeper-9322-70/`。
- 額外 2 mm 單跑已完整稽核：最高抬升 176.9801 mm，左右指觸頂至 1082／1080 步、無兩指互碰；但開爪後移出橋面側倒，仍未承重成屋。`side-deeper-9322-70-details.json`。
- 原 2 mm 程式副本 `.worktree/advanced-grasp-depth2`，提交 `6e6bb25`，保留失敗封包。

## 第 11 段：額外降爪 4 mm（單題完成，同批回歸進行中）

- 同一個 V1 失敗輸入，固定沿脊 −19.5 mm 和閉爪 211 列；額外 4 mm 對應總降爪 5.5 mm。
- 名義橋／屋頂／桌面間隙 5.5502／8.8071／10.3603 mm，通過原門檻；權重及物理設定不變。
- 程式 `0d841db` 已提交並推送，相關測試 270 項通過；選項預設仍為 0。
- 單題輸出 `side-deeper4-9322-70/`，第 1177 步原判定成功；完整稽核 `side-deeper4-9322-70-details.json` 進行中。
- 單題完整稽核已通過：成屋與承重皆成功；預定閉爪前碰頂、抬升碰橋、轉向碰橋及兩指互碰皆為 0。
- 與 V1 第一個不同命令為第 549 步，此前實際物理量完全相同，夾爪命令在共同執行範圍完全相同；最高抬升 177.1174 mm。
- 對照圖 `figures/grasp-height-9322-70.png`，分列 V1 夾失、+2 mm 放置失敗與 +4 mm 單跑成功，不能合算成三個新擺位。
- 同批四題回歸：`run-side-deeper4-9322.cmd`，產物 `side-deeper4-9322/`，日誌 `logs/side-deeper4-9322.log`。尚未報四題結果。
- 更正：該次程序 exit 143，缺少整批 `summary.json`，整批稽核拒絕通過；目前不得列完整 4/4。保留為中斷批次，已向使用者更正先前過早的「四題通過」回報，需用全新目錄重跑。
- 另以明確 `--indices 68 69 70 71` 稽核中斷批次：四份逐題資料皆完整、皆成屋承重，但 `complete_launch=False`，只列部分診斷。輸出 `side-deeper4-9322-partial-details.json`，不補寫原本缺失的整批摘要。

## 第 12 段：9323 基準與 9322 完整重跑

- 9323 第 60–63 題基準執行中，`run-side-control-9323.cmd`，產物 `side-control-9323/`、日誌 `logs/side-control-9323.log`。
- 9322 新完整重跑指令已備妥 `run-side-deeper4-9322-repeat.cmd`，待目前 GPU 工作結束後依序執行，輸出使用全新 `side-deeper4-9322-repeat/`。
- 9322 完整重跑已結束：exit 0、整批摘要存在、完整逐題／命令／預定影像／接觸稽核通過。`side-deeper4-9322-repeat-details.json` 的 `complete_launch=True`，四題皆原判定成功與承重完成。
- 與原對照比較為原判定 3/4 → 4/4、承重 3/4 → 4/4；68、69、70 三對前 440 步命令與物理量相同，71 起步不同。未把單跑或中斷批次重複計入。
- 9323 對照亦已完整稽核：承重 3/4、原判定 2/4；60 只有速度未過、62 抓姿被拒。
- 啟動 9323 候選時，自動核准審查因使用額度耗盡而失敗，動作未執行，不是安全性拒絕。之後依使用者指示收檔提交，不再啟動實驗。
- 下一步：9323 候選同批對跑 → 完整側倒回歸 → 再決定是否採用；正式保留集與歷史 96 題主表保持原樣。

## 扶正流程接線：新權重明確雜湊（程式與測試已完成）

- 原 `house_righting.rollout` 與 `audit` 僅接受歷史 v4 固定權重，無法用新模型驗證後續控制器。
- 新增 `--model-sha256` 明確指定新模型；未指定仍要求歷史權重。新模型執行記錄必須保存同一預期雜湊，稽核必須再明確指定並吻合。
- 不允許將新模型作為 legacy 歷史檔案通過；來源清單、v4 schema 與逐步命令檢查仍維持。
- 新檢查加既有相關測試 64 項通過；另五個扶正流程測試檔 45 項通過，兩組檔案不重複，共 109 項。日誌 `logs/model-pin-before.log`、`model-pin-after.log`、`model-pin-regression.log`。
- 補上任務固定時序檢查：雜湊及 v4 schema 吻合後，仍須為 775 列、閉爪 215、放手 640。新增五項時序案例，最終整組 **114 passed**，見 `logs/model-pin-final.log`；本次真實權重也已載入通過。
- 明確雜湊功能提交 `53f169c` 已推送；時序檢查提交待完成。
- 時序檢查已提交並推送 `54cf223`。候選分支已同步相同接線並與基準整合：`4c5cc48`、`9059cf1`；整合測試 217 項通過。
- PR #79 現在以 PR #78 的 `feat/advanced-local-rebuild` 為基底，只審查抓取候選差異。

## 並行準備：抓取候選（離線已完成，物理待驗）

- 獨立 worktree：`.worktree/advanced-grasp-candidate`；分支 `feat/advanced-grasp-candidate`，基準 `77dfe82`。
- 依序套用原交接的搜尋、降爪、提前閉爪三份差異檔；保留目前錄製的原教師來源。
- 109 項差異檔測試 + 91 項偏航、IK、接觸與放置回歸通過，共 200 項不同測試。
- 日誌：`logs/grasp-candidate-tests.log`、`logs/grasp-candidate-regression.log`。
- 控制器提交 `e8d5de1` 已推送；尚未物理配對，未合併或更新主表。
- 交接提交 `79221da` 已推送；[Draft PR #79](https://github.com/WildPig2077/physical-ai26-course-project/pull/79)。

### 八次小批中途觀察

- 前 4 次嘗試：第 1、2、3 次末段成功，第 4 次失敗。
- 2026-12-30 00:23：第三輪兩環境均末段成功，目前 6 次嘗試中 5 次成功；正在封存第三輪，整批未完成。
- 2026-12-30 00:28：四輪八次嘗試均結束，末段成功 7/8（失敗第 4 次），正在封存最後兩筆；實際保存總數待 finalize 後回讀。
- Recorder 只保存成功示範，失敗第 4 次目前僅保留日誌，尚無完整軌跡可判因。
- 整批仍在錄製，實際保存總數、是否有其他失敗與可否重播均待完成後核對。

## 待完成

1. 新教師小批錄製並回讀保存筆數、影像及八維動作。
2. 檢查切分隔離與逐列重播；保留失敗。
3. 以通過驗證的新資料擬合 VisualIL v4，標示新權重及資料雜湊。
4. 固定開發擺位評估，再進行抓取與扶正控制器配對。

本檔及原始產物位於 Git 忽略目錄，公開提交只收程式、文件與去識別摘要。

## 收檔提交

- 使用者要求直接提交目前進度；已停止實驗，無執行中工作。
- 基準／交接分支最新提交 `e3c20af`，已推送 PR #78。
- 候選證據 `1b1c5da`、最終交接同步 `2ef8787`，已推送 PR #79。
- 9322 完整重跑 4/4 已稽核；9323 僅對照完成，候選未執行。
- 待辦：9323 候選 → 完整側倒回歸 → 控制器選版；正式保留集保持未執行。
