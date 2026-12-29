# 兩件都轉向，原來沒測到的組合能放穩嗎？

[原 48 個 D 家族](house-xy-yaw-d-seeds.md) · [位置與轉角的分格](house-xy-yaw-coverage.md) · [凍結選題](evidence/xy-yaw-gap-selection.csv) · [21 筆結果](evidence/xy-yaw-gap-results.csv)

**新測的 21 種組合，前視原版完成 20 種。** 屋頂在綠橋左側完成 12/12，右側完成 8/9。全部 21 題的實際起步都落在預定空格。加上原來有資料的 27 格，這張表的 48 格都至少測過一次。每個新增格只測一題，還不能推估格內的穩定成功率。

課程 §2.2 要求以資料驗證自訂任務。此次用本組開發題檢查取樣缺口，沒有新增訓練示範、使用保留題或改寫原來的 47/48。

## 哪些格子補到了？

列是紅頂相對綠橋的水平位置，欄是從紅頂轉到橋的最短有號角度。**欄名是角度下界**，每欄寬 30°，最右欄不含 +90°。位置單位為 mm，格號和邊界沿用[原定義](house-xy-yaw-coverage.md#角度分層完整哪些組合還沒有測到)。

每個數字是「種子－題號」。除粗體標示的逾時外，所有新增題均達標。「已有」只表示原先有測量，包含先前逾時的第 9317-31 題。

| 格 | ΔX | ΔY | −90° | −60° | −30° | 0° | 30° | 60° |
|---:|---:|---:|---|---|---|---|---|---|
| 0 | −280 至 −140 | < 0 | 9401-39 | 9401-47 | 9405-27 | 已有 | 9401-43 | 已有 |
| 1 | −140 至 0 | < 0 | 9403-27 | 已有 | 已有 | 9401-15 | 已有 | 已有 |
| 2 | 0 至 140 | < 0 | 已有 | 已有 | 9403-31 | 已有 | 已有 | 已有 |
| 3 | 140 至 280 | < 0 | 9406-15 | 9403-23 | 9411-11 | 已有 | 9410-15 | 9402-19 |
| 4 | −280 至 −140 | ≥ 0 | 9411-43 | 已有 | 已有 | 已有 | 9404-47 | 9407-11 |
| 5 | −140 至 0 | ≥ 0 | 已有 | 9402-15 | 9406-43 | 9405-07 | 已有 | 已有 |
| 6 | 0 至 140 | ≥ 0 | 已有 | 已有 | 已有 | **9403-19 逾時** | 已有 | 已有 |
| 7 | 140 至 280 | ≥ 0 | 已有 | 已有 | 已有 | 已有 | 9409-23 | 9404-35 |

這裡補齊的是相對 XY × 目標轉角。兩件各自的 XY × 朝向、兩件朝向的組合和連續工作空間仍須分別檢查。

## 如何避免按成敗挑題？

1. [選題程式](../../scripts/diagnostics/house_yaw_gap_select.py)只讀原始 D 組家族、位置、角度和格號。由種子 9401 起逐個檢查合法 D 題，每格只取首個未用家族。至 9411 選滿 21 格，共 10 個種子提供新題。選單的 SHA-256 以 `cd587dee079e` 開頭。
2. [執行程式](../../scripts/diagnostics/house_yaw_gap_rollout.py)鎖定選單與 [v4 權重](house-visual-il.md)。同一個 Isaac Sim 5.1.0 程序依序執行，使用本機 RTX 5070 Ti Laptop GPU。維持原 5 步預備、60 Hz 物理與八維控制、30 Hz 相機。原版只用起步前視 RGB、標定和本身關節。轉向由解析規劃處理，沒有啟用[替代轉向](house-yaw-fallback.md)。任何規劃拒絕、逾時或起步跨格都不換題。
3. [回讀程式](../../scripts/diagnostics/house_yaw_gap_audit.py)從影像與模型重建命令，核對軌跡、成敗、接觸與軟體來源。再用預備後的模擬真值換算中心、長軸和實測格，逐案比對名義格。這些真值只用於驗證。

## 第 9403-19 題為何失敗？

成功的 20 題都在第 738 步完成，耗時 12.30 秒，[七軸角度累積 Jerk](../../scripts/analysis/toy_blocks_metrics.py) 中位數 35.93 rad/s²。全部 21 題末 30 步皆有兩層承重、雙指離開，整段指定後牆接觸力皆為零。這項檢查未涵蓋所有接觸。

唯一逾時題的起步目標轉角為 +4.70°，整段有 420 步雙指夾持。末 30 步除紅頂線速外均合格，紅頂有 15 步達到或超過 15 mm/s，峰值 15.634 mm/s。全部條件同時成立最長僅 1 步，未達連續 30 步。因此保留第 1,200 步逾時，時間和 Jerk 欄留空。

`other_conditions_last30` 只用來診斷少了哪個條件，`failure` 沿用原分類，`success` 仍以[完整規則](house-assembly-protocol.md)計算。[固定命令重播](house-speed-followup.md)在 60 Hz 重現了速度和支撐力的交替。120 Hz 下仍有小幅變化，但接觸前後的軌跡也改變。原題維持逾時。

## 如何重現？

在專案根目錄、安裝好專案套件的 Python 環境執行。第一組指令不啟動模擬器。輸出須使用全新路徑。

```bash
python -B -m pytest -q tests/test_house_yaw_gap.py
python -B -m scripts.diagnostics.house_yaw_gap_select --out gap-selection.csv
```

要執行下一組，先在 `model` 準備同一份 v4 權重及必要檔案。回讀既有實測時，改將 `--root` 指向完整原始輸出，包含起步影像、逐步軌跡和摘要。每次新渲染的像素及物理結果可能有差異。

```bash
python -B -m scripts.diagnostics.house_yaw_gap_rollout --selection gap-selection.csv --model-dir model --out-dir gap-run --headless --enable_cameras --device cuda:0
python -B -m scripts.diagnostics.house_yaw_gap_audit --selection gap-selection.csv --model-dir model --root gap-run --out gap-results.csv
```
