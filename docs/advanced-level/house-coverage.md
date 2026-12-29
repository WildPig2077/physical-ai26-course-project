# House Assembly｜55 回合示範的位置覆蓋驗證

**兩份覆蓋規格都未達標。** 綠橋位置、紅屋頂位置、兩者的相對位置各有 4/8 格達標。55 回合的紅屋頂全在綠橋的環境座標 +X 一側。拿實際開發起步位置對照，20 題之中，只有 4 題同時符合兩份規格的覆蓋條件。

課程《Robot Learning from Evaluation Feedback》§2.2、§6 要求說明自訂任務、驗證工具與實驗結果。本組沿用[課程資料驗證流程](../data_verification.md)，新增[相對位置驗證軸](../../packages/data_verification/src/data_verification/axes/relative_pose/)。本頁格網、門檻與實驗切分均為本組設計，僅適用於固定朝向、採用物件根節點座標的第一輪資料。

## 核對範圍

| 項目 | 本次實測或依據 |
|---|---|
| 示範母數 | `house_assembly_iter1`，已保存 55 回合，每回合 775 列，共 42,625 列。每個格網每回合只計一次。未併入其他試錄或開發案例 |
| 資料識別 | `data/chunk-000/file-000.parquet` 的 SHA-256 為 `9b5e350873915274a8c64064347336c949ab22b88a05952a4c3a44a8a1d77167` |
| 錄製種子 | 用候選 seed 101、兩個平行環境及 56 次嘗試重建燈光序列。55 個已保存回合全數匹配，從 0 起算的嘗試 12 未匹配。未匹配原因不明，無法據此計算教師成功率 |
| 覆蓋核對 | 由原始資料另建 RDF store，執行 `verify` 與 SPARQL 查詢，再以 Parquet 首列逐格重算。分格不使用隨機數 |
| 開發母數 | [固定開發集](splits/dev_cases.json)的產生種子為 20261229。每個 [VisualIL](house-visual-il.md) 版本各跑相同的 20 題。v1、v2 使用雲端紀錄，v3 分開列出本機與雲端紀錄。覆蓋比較只使用各自的實測起步日誌 |

依[資料讀取規則](../../packages/data_verification/src/data_verification/dataset.py)，示範位置取每回合最小 `frame_index` 的 `object_position.green_block` 及 `object_position.red_block`，本批都是第 0 列。開發位置讀取[評測器](../../scripts/advanced/eval_house_visual_il.py)在五步共同起步後、學生下達第一筆命令前寫入的 `factors.object_position`。兩端採用相同的環境局部座標與公尺單位，但不能將示範第一列當成重設前的精確位姿。

## 示範缺少哪些格

達標率為「達到最低回合數的格數 ÷ 該格網總格數」。以下數字均為實際回合數。依[格網實作](../../packages/data_verification/src/data_verification/grid.py)，內部邊界歸入右方或上方的格子，最外側上限納入最後一格。範圍外的數值不截到邊界。

### 物件絕對位置

[object_pose.ttl](specs/object_pose.ttl) 對兩個物件分別設定 4 × 2 格，每格至少 4 回合。表中列標為 Y、欄標為 X，單位皆為 m。

| 物件 | Y 區間 | 3.22～3.29 | 3.29～3.36 | 3.36～3.43 | 3.43～3.50 |
|---|---|---:|---:|---:|---:|
| 綠橋 | 0.78～0.86 | 12 | 17 | **0** | **0** |
| 綠橋 | 0.86～0.94 | 14 | 12 | **0** | **0** |
| 紅屋頂 | 0.78～0.86 | **0** | **0** | 11 | 17 |
| 紅屋頂 | 0.86～0.94 | **0** | **0** | 16 | 11 |

綠橋缺少兩個較高的 X 區間，紅屋頂缺少兩個較低的 X 區間，兩排 Y 都缺。每個物件的八格共 55 回合，各 4/8 格達標。驗證器共回報 8 格違規。

### 紅屋頂相對綠橋的位置

[relative_pose.ttl](specs/relative_pose.ttl) 定義 $(\Delta X,\Delta Y)=(X_{紅}-X_{綠},Y_{紅}-Y_{綠})$，4 × 2 格，每格至少 6 回合。表中列標為 ΔY、欄標為 ΔX，單位皆為 m。

| ΔY 區間 | −0.24～−0.12 | −0.12～0 | 0～0.12 | 0.12～0.24 |
|---|---:|---:|---:|---:|
| −0.16～0 | **0** | **0** | 11 | 16 |
| 0～0.16 | **0** | **0** | 11 | 17 |

ΔX 實際範圍約 +55.47～+208.61 mm。四個 ΔX 為負的格子全部為空。相對位置共 55 回合，4/8 格達標，驗證器回報 4 格違規。只計這個格網，填滿缺口至少需要 $4\times6=24$ 個落在指定格子的有效新回合。這是理論下限，未計失敗嘗試，也不能保證兩個絕對位置格網同步達標。

兩份檢查的資料錯誤與警示均為 0。覆蓋不足列在 `violations`，因此兩份規格都回傳 `coverage spec NOT met`。若將來改用幾何中心或納入旋轉，需要重新定義規格及驗證，不能沿用本表的覆蓋標籤。

## 與實際開發案例對照

`compare` 以每題的實測起步位置查詢訓練格子是否達標。物件位置軸要求紅、綠各自所在格都達標。兩份規格同時覆蓋還要求相對位移所在格達標。單格有資料但不足門檻、完全空格和超出範圍均算未覆蓋。

| 20 題中符合條件的題數 | v1 雲端 | v2 雲端 | v3 本機 | v3 雲端 |
|---|---:|---:|---:|---:|
| 綠橋位置已覆蓋 | 6 | 6 | 6 | 6 |
| 紅屋頂位置已覆蓋 | 8 | 8 | 8 | 8 |
| 紅、綠位置都已覆蓋 | 4 | 4 | 4 | 4 |
| 相對位移已覆蓋 | 12 | 12 | 12 | 12 |
| 兩份規格同時覆蓋 | 4 | 4 | 4 | 4 |
| 兩份規格同時覆蓋的成功數／題數 | 4/4 | 4/4 | 4/4 | 3/4 |
| 至少一份規格未覆蓋的成功數／題數 | 16/16 | 16/16 | 16/16 | 16/16 |
| 全部成功數／題數 | 20/20 | 20/20 | 20/20 | 19/20 |

三版共同覆蓋的案例編號為 `dev_in_dist_right_01`、`_02`、`_04`、`_05`。另外 8 題只有相對位置覆蓋，8 題兩份規格都未覆蓋。20 題中有 6 題至少一個物件超出絕對格網，包含兩題抽樣標籤為 `in_dist_right` 的案例。因此抽樣名稱不能代替實際覆蓋判定。

雲端 v3 的 `dev_in_dist_right_04` 在兩份規格都覆蓋的範圍內，仍因屋頂速度未能連續 30 步低於[任務門檻](../../packages/simulator/src/simulator/tasks/house_assembly/success.py)而超時。本機 v3 同題成功。這個差異不能歸因於覆蓋不足。

四份日誌重複比較相同的 20 個擺位。開發結果顯示學生可完成這一批含未覆蓋格的案例，無法證明所有未覆蓋區域都能成功，也未測出補採的因果效果。任務成功判定與接觸檢查另列，單靠日誌成功欄位不能排除碰桌。此頁不使用保留集。

## 如何重現

從專案根目錄執行，使用已安裝本專案 `data_verification` 與 PyArrow 的 Python 環境。下方以 PowerShell 為例。請先備妥該批資料的 `data/` 與 `meta/`，並使用新的輸出目錄。覆蓋驗證不需影片或 Isaac Sim。

```powershell
$data = 'datasets/local/house_assembly_iter1'
$out = 'outputs/advanced/coverage-check'
$store = "$out/stores/house_assembly_iter1"
$specs = @('docs/advanced-level/specs/object_pose.ttl', 'docs/advanced-level/specs/relative_pose.ttl')

python -B scripts/diagnostics/house_recording_order.py --dataset $data --seed 101 --num-envs 2 --attempts 56
python -B scripts/store.py ingest --dataset $data --task HCIS-HouseAssembly-SingleArm-v0 --stores "$out/stores"
python -B scripts/store.py verify --store $store --spec @specs --format text --no-figures --json "$out/verify.json"
```

本批 `verify` 預期結束碼為 1。先核對 JSON 中兩份 `checks` 的 `errors`、`warnings` 皆空，`violations` 分別為 8 和 4。完整格數在 `checks[].axes[].coverage[].counts`。接著可查詢格子和缺口。

```powershell
python -B scripts/store.py query --store $store --query-file queries/cell_counts.rq --format json
python -B scripts/store.py query --store $store --query-file queries/uncovered_cells.rq --format json
python -B scripts/store.py query --store $store --query-file queries/uncovered_relative_pose.rq --format json
```

對照開發案例時，依[學生評測流程](house-visual-il.md)取得各版本的完整 `rollout.jsonl`。下方假設雲端的三份日誌分別放入 `dev-v1`、`dev-v2`、`dev-v3`，本機 v3 放入 `dev-v3-local`。檢查各檔含 20 筆有效案例。

```powershell
foreach ($v in '1', '2', '3', '3-local') {
    $log = "outputs/advanced/reproduction/dev-v$v/rollout.jsonl"
    python -B scripts/store.py compare --store $store --spec @specs --rollout-log $log --format text --no-save --no-figures --json "$out/compare-v$v.json"
}
```

本批 `compare` 預期結束碼為 0，未覆蓋的案例會列為警示。驗收看每份 JSON 的 `combined[0]`，應為 `runs=20`、`runs_in_distribution=4`、`fully_covered=false`。保留輸出在本機，原始 JSON 可能含執行路徑。
