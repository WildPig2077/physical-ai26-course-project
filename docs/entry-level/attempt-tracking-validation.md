# 積木入盒｜US1 逐次追蹤驗收

依課程 §5.4，LeRobot v3 示範需可讀回檢視。本組依 [T004 紀錄契約](attempt-record-contract.md) 與 [T005 驗收矩陣 §2](validation-matrix.md#2-us1-每次示範嘗試可追溯t007-至-t014)，查核每次嘗試到寫入索引的對應，以及停止、沒影格、判定或寫入例外的紀錄。

## 審查前版本的環境與方法

| 來源 | 設定值、單位與可調性 | 驗證方式 |
|---|---|---|
| 本機執行 | Windows 11、NVIDIA RTX 5070 Ti、Isaac Sim 5.1.0、DirectX 12 | 從 Windows 原生 Python 啟動，每案使用獨立模擬器程序。 |
| 程式與設定 | 錄製程式基準 `61a3452`、BridgeCompound 積木任務、seed `17`、2 個環境、前視及腕部 RGB。批次固定控制步與物理步均為 1/60 s。 | 實際啟動路徑與參數見各批 `batch.json`。 |
| 測例輸入 | 依矩陣設定成敗、掉落、停止、無影格與例外。正常短測在第 9 個控制步結束。 | 使用真實 Isaac Lab 環境、相機和 LeRobot 寫入器。成敗由測例指定。 |
| 讀回與對帳 | 試錄品質通過的寫入筆數計入採用。案例 8 刻意排除寫入的那筆。 | 使用 PyAV 解碼雙視角首末列，核對 frame index、episode index、有效影格筆數及首列三顆積木座標，再執行 T012。 |

## 審查前版本的預期與實測

四個數依序是 **A 實際開始嘗試、J 結尾判成功、W 確認寫入、I 驗收採用**，單位皆為筆。A 不含未執行的槽位，J 只計結尾判定為 true 的嘗試。對帳差額分別為 A−J、J−W、W−I。

| T005 測例 | 預期 A／J／W／I（筆） | Windows 實測 A／J／W／I（筆） | 實際回查 |
|---|---|---|---|
| 1. 每輪一成一敗，交換成功環境 | 4／2／2／2 | 4／2／2／2 | 第 0 輪 env1 對到 episode 0，第 1 輪 env0 對到 episode 1。 |
| 2. env0 掉落，env1 受牽連 | 2／0／0／0 | 2／0／0／0 | env0 記自身掉落失敗，env1 記受牽連中止，兩者結尾判定均為 false。 |
| 3. 第 3 步手動停止 | 2／0／0／0 | 2／0／0／0 | 兩筆皆為手停中止，未執行結尾判定，零影格且沒有索引。 |
| 4. 首輪全成，第二輪第 8 步手停 | 4／2／2／2 | 4／2／2／2 | 保留首輪 episode 0、1；次輪兩筆中止，第三輪未啟動。 |
| 5. 首輪全敗，末輪 env0 成功 | 4／1／1／1 | 4／1／1／1 | 末輪 env0 的 episode 0 只寫入一次。 |
| 6. 第二輪結尾判定前拋錯 | 4／1／1／1 | 4／1／1／1 | 首輪 env0 的 episode 0 可回讀，次輪兩筆中止，測例記錄碼 1，外層程序退出碼 0。 |
| 7. 兩筆判成功，env0 寫盤前拋錯 | 2／2／0／0 | 2／2／0／0 | env0 寫入失敗，env1 匯出受牽連而丟棄；保留兩筆結尾判定，測例記錄碼 1，外層程序退出碼 0。 |
| 8. env0 零影格，env1 品質排除 | 2／2／1／0 | 2／2／1／0 | env0 無索引；env1 寫入 episode 0，試例品質判定排除，索引仍可反查。 |
| 9. 結尾判定拋錯 | 2／0／0／0 | 2／0／0／0 | 兩筆判定未知，保留例外，無確認寫入。 |

審查前的測例內部檢查合計 **26／10／7／6 筆**，其中 2 筆結尾判定未知。共回讀 7 筆已寫入示範的前視、腕部及首末列。所有批次的 T012 對帳均通過。

以案例 1 的隔離副本複製鍵 `us1-win-case-1/0/0` 並移除 `us1-win-case-1/0/1`。[T012 對帳工具](../../scripts/analysis/summarize_attempts.py)回傳 1，列出重複鍵、孤立場景與缺少來源的 episode 0。所有原始批次紀錄均保留。

## 錄製指南的正常教師小批試跑

以 PR #44 的錄製程式版本 `7e7dffc` 直接執行[錄製指南](../data_collection.md)的 `generate.py` 範例。Windows 使用 DirectX 12。BridgeCompound、2 個環境、預定 4 次嘗試、seed 17、雙相機與 `local/blocks-pilot-001` 沿用範例。正常狀態機跑完兩輪，退出碼 0。

| 輪次 | env0 入盒判定 | env1 入盒判定 | LeRobot 實際寫入（筆） |
|---|---|---|---|
| 第一輪 | 未達標 | 未達標 | 0 |
| 第二輪 | 未達標 | 達標 | 1，env1 對到 episode 0 |

實測 A／J／W／I 為 **4／1／1／0 筆**。已寫入的 episode 0 從控制第 6 步到第 2,430 步，共 **2,425 幀**。前視、腕部、首末資料列及首列三顆積木位置均可回讀，T012 對帳退出碼為 0。該筆尚待品質驗收。原始紀錄、雙視角影片及讀回摘要由本機 `outputs/entry-level/blocks-pilot-001/log.md` 索引。

## 使用者 Windows 重跑

| 批次 | 實測 A／J／W／I（筆） | 回讀結果 |
|---|---|---|
| `blocks-pilot-20261226-203422` 正常教師錄製 | 4／1／1／0 | 兩輪跑完，第二輪 env1 寫入 episode 0。共 2,425 幀，雙視角和首末列可讀，T012 對帳無差異。這筆仍待品質驗收。 |
| `us1-case6-20261226-200626-case-6` 視窗故障測例 | 4／1／1／1 | 第一輪 env0 寫入的 episode 0 在次輪例外後仍可回讀。次輪兩筆記為中止，採用只供測例驗收。 |

兩批結果各自保存，先前九組控制測例的統計維持原分母。本機批次索引在 `outputs/entry-level/us1/index.md`。

## 證據與適用範圍

本機摘要與批次索引在 `outputs/entry-level/us1/`，逐批的 `log.md`、逐次紀錄、初態、判定和日誌在 `outputs/entry-level/us1-win-case-<案例>/`。雙視角影片與 Parquet 在本機 `datasets/us1-win/local/` 下。原始 Windows 路徑仍可由各批 `batch.json` 追查。

這次驗收涵蓋 Windows DirectX 12 上兩環境、雙相機、由狀態機啟動的新 LeRobot v3 資料集。T005 的續錄另為條件測例，本次未驗證 `--resume`、HDF5 或其他 Recorder 模式。正常教師試跑只覆蓋上述小批場景。這些試錄不進入正式訓練清單。


## PR #44 審查後的驗證方式

以 [T004 §7](attempt-record-contract.md#7-結果缺值與數量的共用語意) 區分任務結果和錄製判定。九組短測只注入結尾判定，預期 A／J／W／I 為 **26／10／7／0 筆**。沒有首次達標的獨立證據，已回讀的示範仍待確認任務結果。案例 2 以第 9 步注入掉落，核對自身掉落、受牽連中止與已觀察的失敗階段。固定另一環境初態及命令、比較搬運途中有無掉落的 [#18](https://github.com/WildPig2077/physical-ai26-course-project/issues/18) 對照仍待驗證。首次達標計時由 T040 接續。

從模擬器環境逐案執行 [診斷腳本](../../scripts/diagnostics/validate_attempt_tracking.py) 的 `record <批次目錄> --case <編號>`。使用新的批次目錄及 `HF_HUB_OFFLINE=1`。案例 6、7 預期回傳非零，父程序將實際退出碼寫入 `process-result.json`，並核對 `fixture-result.json` 的測例記錄碼。九組錄完後執行 `review <批次目錄>`，檢查雙視角、首末列、盒位和無首幀的原因，另記 T012 對帳結果。已有 `batch.json` 的目錄重跑 `generate.py` 預期在開始錄製前退出 1。


### 離線回歸實測

以 PR #44 審查前的案例 1 原始資料和隔離副本驗證。原始批次以 `--verify-first-frame` 回讀後退出 0。移除 `us1-win-case-1/0/0` 的失敗列及其場景，T012 定位缺少的鍵並退出 1。交換兩筆 4 幀示範的寫入索引後，metadata 對帳退出 0，首列回讀在兩個嘗試鍵各報出三顆積木的位置差異並退出 1。

本機離線測試共 154 項通過，涵蓋原有旋轉盒、逐環境遮罩、末輪 reset 與 audit，以及 T012 的整輪刪除、空 reset、影格狀態、步序與採用理由。六個 `make test` 所列測試檔同批通過。


### Windows 錄製與回讀實測

在 Windows Isaac Sim 5.1.0／DirectX 12 重錄九組雙環境、雙相機測例。合計 **26／10／7／0 筆**，2 筆結尾判定未知。23 筆有有效首幀的嘗試皆保存首幀盒位，另外 3 筆附零影格原因。7 筆已寫入示範均通過雙視角、首末列及首列位置回讀。

| 測例 | 測例記錄碼 | Windows 父程序收到的退出碼 | T012 對帳退出碼 |
|---|---:|---:|---:|
| 1–5、8、9 | 0 | 0 | 0 |
| 6，結尾判定前例外 | 1 | 1 | 0 |
| 7，寫入前例外 | 1 | 1 | 0 |

直接以 Windows 父程序執行 `generate.py` 指向已有 `batch.json` 的目錄，回報批次已存在並退出 1。原檔雜湊一致，目錄中只有原檔。本機證據索引為 `outputs/entry-level/pr44-review/verification/summary.json`。Windows 若因 Arrow 快取鎖的路徑過長無法回讀，可用 `HF_DATASETS_CACHE` 指向較短的本機路徑。修正後的長回合教師錄製與續錄仍待驗證。


### 第二輪審查的補測

第二輪離線回歸共 159 項通過。

- 合成 3,601 步的回合，控制步長為 1/60 秒。首次達標在第 3,600 步可採用，第 3,601 步超過 60 秒，錄製紀錄介面及 T012 均拒絕採用。舊版案例 1 的兩筆採用欄位保留，對帳計為待驗並列出兩個鍵。該批另有首幀盒位缺值，對帳逐鍵回報。
- T012 定位帶前導零的環境鍵、空白寫入狀態、只剩步號的 reset，以及刪除首幀紅塊或盒位。位姿來自外部紀錄。選用首列回讀時，資料集的三顆積木位置仍逐顆比對。
- 對九批 Windows 錄製重跑 `review`。原始判定報表 `summary.json` 為 **26／10／7／0**。在隔離副本加入事先指定的首次達標步與品質結果，`summary-fixture-outcomes.json` 為 **26／10／7／6**。案例 1、4、5、6 各採用 2、2、1、1 筆。案例 2 在副本標記掉落前已知未達標，env0 記自身失敗，env1 記受牽連中止。九個原始 `attempts.csv` 的雜湊均相同。首次達標的逐步量測仍由 T040 接續。


### 第三輪審查：品質採用與紀錄一致性

**依據與範圍。** 作業 §5.4 要求蒐集並檢視 LeRobot v3；本組依 T004 第 3、7 節及 T005 的品質驗收規則，將寫入、待驗與採用分開。此次修改以 `9451a57` 為基準，只調整 `AttemptLog.set_inclusion` 與 T012 對帳，不重錄模擬器資料。

**合成測試結果。** 首次達標恰為 60 秒、確認寫入的示範，原本可以用 Recorder 的 `awaiting_quality_review` 當成採用理由，且 T012 計採用 1、待驗 0、退出 0。修正後介面拒絕 `awaiting_` 開頭的待驗理由；對直接修改 CSV 的同類情況，T012 定位嘗試鍵、退出 1、採用計 0、待驗計 1。明確品質通過仍可採用，品質排除仍計未採用，空白理由仍報錯。這些結果來自合成資料，不代表正式示範的品質判讀。

T012 同時核對有效影格數不得大於 `last_frame_step - first_frame_step + 1`（單位為幀，每控制步最多一筆）、結尾判定步須位於嘗試起訖步內，且已有判定結果或判定異常時須保留來源；缺少結束原因亦報錯。新增 15 項回歸，其中 11 項在修正前重現缺口；修正後採用與對帳兩個測試檔共 30 項通過。

九個離線測試檔共 **174 項通過**（Linux，一般環境，pytest 9.2.0），含 `make test` 所列六檔與原有旋轉盒、逐環境遮罩、末輪 reset 及 audit。首次完整回歸因 Hugging Face 預設快取不可寫而有一項失敗；改用 `/tmp` 後整組通過，僅有 torchvision 既有影片 API 棄用警告。

從本 worktree 啟用一般環境，將 `ISAACLAB_ROOT` 指向已初始化的主專案 Isaac Lab。重跑指令如下，快取放在可寫入的本機目錄：

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 HF_HUB_OFFLINE=1 \
HF_DATASETS_CACHE=/tmp/physical-ai-attempt-test-cache \
ISAACLAB_ROOT=../../dependencies/IsaacLab PYTHONPATH=packages/data_verification/src \
../../.venv/bin/python -m pytest -q \
  tests/test_external_task_resolver.py tests/test_rollout_wiring.py \
  tests/test_object_position_coverage.py tests/test_rollout_comparison.py \
  tests/test_image_augmentation_and_object_property.py tests/test_episode_buffers.py \
  tests/test_toy_blocks_success.py tests/test_attempt_log.py tests/test_summarize_attempts.py
```

**既有資料相容性。** 本機 `us1-win-case-1` 至 `us1-win-case-9` 九批舊版資料，以修改前後的 T012 各跑一次 `verify_first_frame=True`，逐批報表完全一致，合計仍為 26／10／7／0 筆。舊資料的首幀盒位等既有缺值仍照常報錯，這是相容性比較，不宣稱九批均通過現行驗收。九份原始 CSV 的 SHA-256 均未改變。本機證據位於 `outputs/entry-level/pr44-review/third-review-compatibility.json`。

**未驗證與交接。** 本次未新增 Windows／Isaac Sim 錄製或雙視角影片回讀；既有模擬器證據沿用前節，正式首次達標量測仍由 T040 接續。品質通過理由由驗收者依證據填寫，程式不自動判讀影片品質。搬運中掉落對照、續錄及長回合教師錄製維持待驗。
