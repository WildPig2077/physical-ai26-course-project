# 積木入盒｜US1 逐次追蹤驗收

依課程 §5.4，LeRobot v3 示範需可讀回檢視。本組依 [T004 紀錄契約](attempt-record-contract.md) 與 [T005 驗收矩陣 §2](validation-matrix.md#2-us1-每次示範嘗試可追溯t007-至-t014)，查核每次嘗試到寫入索引的對應，以及停止、沒影格、判定或寫入例外的紀錄。

## 環境與方法

| 來源 | 設定值、單位與可調性 | 驗證方式 |
|---|---|---|
| 本機執行 | Windows 11、NVIDIA RTX 5070 Ti、Isaac Sim 5.1.0、DirectX 12 | 從 Windows 原生 Python 啟動，每案使用獨立模擬器程序。 |
| 程式與設定 | 錄製程式基準 `61a3452`、BridgeCompound 積木任務、seed `17`、2 個環境、前視及腕部 RGB。批次固定控制步與物理步均為 1/60 s。 | 實際啟動路徑與參數見各批 `batch.json`。 |
| 測例輸入 | 依矩陣設定成敗、掉落、停止、無影格與例外。正常短測在第 9 個控制步結束。 | 使用真實 Isaac Lab 環境、相機和 LeRobot 寫入器。成敗由測例指定。 |
| 讀回與對帳 | 試錄品質通過的寫入筆數計入採用。案例 8 刻意排除寫入的那筆。 | 使用 PyAV 解碼雙視角首末列，核對 frame index、episode index、有效影格筆數及首列三顆積木座標，再執行 T012。 |

## 預期與實測

四個數依序是 **A 實際開始嘗試、J 結尾判成功、W 確認寫入、I 驗收採用**，單位皆為筆。A 不含未執行的槽位，J 只計結尾判定為 true 的嘗試。對帳差額分別為 A−J、J−W、W−I。

| T005 測例 | 預期 A／J／W／I（筆） | Windows 實測 A／J／W／I（筆） | 實際回查 |
|---|---|---|---|
| 1. 每輪一成一敗，交換成功環境 | 4／2／2／2 | 4／2／2／2 | 第 0 輪 env1 對到 episode 0，第 1 輪 env0 對到 episode 1。 |
| 2. env0 掉落，env1 受牽連 | 2／0／0／0 | 2／0／0／0 | env0 記自身掉落失敗，env1 記受牽連中止，兩者結尾判定均為 false。 |
| 3. 第 3 步手動停止 | 2／0／0／0 | 2／0／0／0 | 兩筆皆為手停中止，未執行結尾判定，零影格且沒有索引。 |
| 4. 首輪全成，第二輪第 8 步手停 | 4／2／2／2 | 4／2／2／2 | 保留首輪 episode 0、1；次輪兩筆中止，第三輪未啟動。 |
| 5. 首輪全敗，末輪 env0 成功 | 4／1／1／1 | 4／1／1／1 | 末輪 env0 的 episode 0 只寫入一次。 |
| 6. 第二輪結尾判定前拋錯 | 4／1／1／1 | 4／1／1／1 | 首輪 env0 的 episode 0 可回讀，次輪兩筆中止，保留例外與退出碼 1。 |
| 7. 兩筆判成功，env0 寫盤前拋錯 | 2／2／0／0 | 2／2／0／0 | env0 寫入失敗，env1 匯出受牽連而丟棄；保留兩筆結尾判定與退出碼 1。 |
| 8. env0 零影格，env1 品質排除 | 2／2／1／0 | 2／2／1／0 | env0 無索引；env1 寫入 episode 0，試例品質判定排除，索引仍可反查。 |
| 9. 結尾判定拋錯 | 2／0／0／0 | 2／0／0／0 | 兩筆判定未知，保留例外，無確認寫入。 |

九組皆通過。合計 **26／10／7／6 筆**，其中 2 筆結尾判定未知。共回讀 7 筆已寫入示範的前視、腕部及首末列。所有批次的 T012 對帳均通過。

以案例 1 的隔離副本複製鍵 `us1-win-case-1/0/0` 並移除 `us1-win-case-1/0/1`。[T012 對帳工具](../../scripts/analysis/summarize_attempts.py)回傳 1，列出重複鍵、孤立場景與缺少來源的 episode 0。所有原始批次紀錄均保留。

## Windows 重跑

使用[錄製指南](../data_collection.md#積木入盒逐次追蹤t007t014)設好 `$python`、`PYTHONPATH` 與 Isaac Sim 變數。每次用新的輸出路徑，驗收資料保存到獨立的 LeRobot 目錄。

```powershell
$env:HF_HUB_OFFLINE = '1'
$runName = 'us1-check-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
$run = "outputs/entry-level/$runName"
$env:HF_LEROBOT_HOME = Join-Path $PWD "datasets/$runName"
foreach ($case in 1..9) {
    & $python scripts/diagnostics/validate_attempt_tracking.py record $run --case $case '--kit-args=--/app/vulkan=false'
    $expected = if ($case -in 6, 7) { 1 } else { 0 }
    if ($LASTEXITCODE -ne $expected) { throw "Unexpected exit code in case $case" }
}
& $python scripts/diagnostics/validate_attempt_tracking.py review $run
```

`review` 只針對固定的診斷場景，讀回成功寫入的 episode 後填入測例採用欄位。個別批次的 `summary.json` 含逐次嘗試與對帳差額。

## 證據與適用範圍

本機摘要與批次索引在 `outputs/entry-level/us1/`，逐批的 `log.md`、逐次紀錄、初態、判定和日誌在 `outputs/entry-level/us1-win-case-<案例>/`。雙視角影片與 Parquet 在本機 `datasets/us1-win/local/` 下。原始 Windows 路徑仍可由各批 `batch.json` 追查。

這次驗收涵蓋 Windows DirectX 12 上兩環境、雙相機、由狀態機啟動的新 LeRobot v3 資料集。T005 的續錄另為條件測例，本次未驗證 `--resume`、HDF5 或其他 Recorder 模式，也未執行未注入成敗的完整教師驗收。這些試錄不進入正式訓練清單。
