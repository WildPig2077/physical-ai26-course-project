# House Assembly｜VisualIL 的使用與重現

課程《Robot Learning from Evaluation Feedback》§2.2、§6 允許進階自訂任務與學習方法。以下四版的解碼方式、控制頻率與驗收方式均為本組在[固定朝向堆疊任務](house-assembly-protocol.md)的設計。這份說明不涵蓋隨機轉向與扶正。

## 如何選版

[共用訓練與推論程式](../../scripts/advanced/house_visual_il.py)預設訓練 **v1**。要採用 **v4**，訓練時指定 `--version 4`，評測時明確傳入 v4 的權重目錄。使用 v3 時將下方的版本數字改為 3。載入器依 NPZ 內的版本選擇解碼，不依檔名猜測。需要鎖版可用 `VisualIL(path, expected_version=4)`。

| 本組版本 | 對同一份示範的處理 | 凍結權重 SHA-256 前 12 碼 |
|---|---|---|
| v1 | 學習手掌位姿並經逆運動學轉回七個關節角目標 | `4e2761731da8` |
| v2 | 在起步及開合事件附近保留原命令，其餘使用標準差 4 步的對稱高斯平滑 | `6dccbc066501` |
| v3 | 沿用 v2 擬合係數，調整閉爪前手掌下降高度。閉爪命令起與同輸入 v2 完全相同 | `dc27c9320f8a` |
| v4 | 沿用 v3 的擬合係數與夾爪時序，接近與夾持時將手掌目標平滑提高 5 mm，開爪後逐漸歸零 | `db42e1aff668` |

四版都以 60 Hz 每步輸出一筆八維命令，包含七軸絕對角度目標（rad）及二值夾爪命令（+1 開、−1 關）。模型只在起步讀取前視 RGB 和自身關節。**中途沒有視覺修正**。介面保留腕部參數，但本模型沒有使用腕部影像、物件真值、教師階段或案例編號。

## 如何從示範產生命令

本組原始訓練批次含 55 回合，每回合 775 列，共 42,625 列。前視首圖取兩個色塊中心。以示範命令經順向運動學得到的抓取及放置手掌 XY 為目標，分別擬合紅屋頂及綠橋的影像座標投影，再回歸各時間步的平移量。手掌高度、旋轉、關節參考與夾爪開合皆自示範統計。起步從本次實測關節角銜接示範後段。

此批命令由第 0 列開始，第 215 列閉爪，第 640 列重新開爪，分別對應執行後第 216 與 641 步。實際指距達標與解除接觸的時間要看物理紀錄。v3 在第 107 列到 215 列之間，以 $10t^3-15t^4+6t^5$ 內插手掌在機械臂底座座標的高度，$t$ 是區間內正規化時間。重新解算中間各列的關節目標並平滑，再保留從第 215 列開始的 v2 命令。早期軌跡會影響後續物理狀態，不能據此推定實際抓取結果相同。

### v4 為何提高抓取高度

在相同的 [20 題開發集](splits/dev_cases.json)上，雲端 v3 的接觸診斷有 15 題在閉爪前量到右指對桌的非零法向力。這 15 題中，右指參考點離桌最近時仍有 8.14～8.21 mm。這是工具座標原點的高度，不能直接當作碰撞幾何最低點。以首次受力前 12 步的參考點高度作二次擬合，外推第 205～215 步，最低估計為 3.65 mm。依約 4.5 mm 的差距，本組選擇單一 **+5 mm** 候選。外推只用來決定候選，實際碰桌須另看接觸力。

v4 先解出 v3，再沿機械臂底座座標的 Z 軸調整掌心目標，重解七軸關節角，保留原有 XY 和朝向目標。第 107～215 列用上述五次多項式由 0 增至 5 mm。抬高夾持點可能使屋頂在手中相對更低，故持續偏移至第 640 列，從開爪到第 774 列才平滑退回 0。夾爪命令、總列數、相機和[任務成功條件](../../packages/simulator/src/simulator/tasks/house_assembly/success.py)均未變更。

本機和雲端 v4 各在這 20 題完成並通過末 30 步支撐檢查。參見[兩機實測與放手品質](house-assembly-baseline.md)。第 640 步量得屋頂底面中心與橋頂間隙的中位數由本機 v3 的 3.00 mm 增為 6.23 mm。檢查碰桌時也要看放手落差和落下時的接觸力。這是已用於診斷的開發集，不能推算獨立測試成功率。本機與雲端的物理結果須分開報告。

## 重訓與離線核對

先確認程式的 `--help` 包含 `--version {1,2,3,4}`。PR #63 的版本只有前三版。Git 不含原始示範、權重或可攜包。[稽核表](evidence/audits.csv)的 `implementation_sha256` 是原實驗程式，v4 開頭為 `fa15d498171f`。核對工具的 `shared_source_sha256` 指支援四版的共用程式，內容不同時應以相同輸入重算命令比對。

在專案根目錄執行。純推論只需 Python 與 NumPy。重訓需 PyArrow、PyAV，回讀開發證據另需 Pillow。以下 PowerShell 範例假定已備妥本組單分片、等長、前視影片標記為 60 fps 的 LeRobot 資料。相機採樣為 30 Hz，60 fps 時間軸會重複影格。輸出目錄請選新路徑。

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$data = 'datasets/local/house_assembly_iter1'
$out = 'outputs/advanced/reproduction'
foreach ($v in 1, 2, 3, 4) {
    python -B scripts/advanced/house_visual_il.py --dataset $data --version $v --out "$out/v$v"
}
python -B -m pytest -q -p no:cacheprovider tests/test_house_visual_il.py
```

各版輸出 `model.npz` 與 `training.json`。後者保存資料來源、程式與模型雜湊、事件列及訓練集擬合誤差。雜湊受 NumPy 版本、平台整數型別和數值函式庫影響。應分開報告權重檔一致與推論命令一致。

若已取得本組另行提供的 v4 可攜包，在專案根目錄用[離線驗證器](../../scripts/advanced/verify_house_visual_il.py)檢查。可攜包內附凍結版程式、單一權重、載入說明與 SHA-256 清單。驗證器只允許已知的凍結程式及模型雜湊。以下第一行用合成首圖檢查所有命令和額外的待命步，第二行再比對本機重訓權重。單獨載入模型時不必提供壓縮包。

```powershell
$zip = 'house-visual-il-v4-portable.zip'
python -B scripts/advanced/verify_house_visual_il.py --version 4 --package $zip
python -B scripts/advanced/verify_house_visual_il.py --version 4 --package $zip --model-dir "$out/v4"
```

v4 可攜包將權重與程式放在 ZIP 根目錄。舊版可攜包保留各自子目錄。請直接使用原始壓縮包進行雜湊核對。同時傳入 `--package` 和 `--model-dir` 時權重檔必須與凍結包完全相同。自行重訓產物可只傳 `--model-dir` 檢查，不能據此宣稱雜湊相符。

使用模型時，請在每回合重設，再以共同起步後的第一張前視 RGB（480×640×3、uint8）和九維實測關節值（七軸 rad、雙指 m）選取第一列。範例內的 `front_rgb`、`q9` 來自當次觀測。

```python
from scripts.advanced.house_visual_il import VisualIL

student = VisualIL("outputs/advanced/reproduction/v4", expected_version=4)
student.reset()
first = student.predict(front_rgb, None, q9)
second = student.predict(None, None, None)
```

每次呼叫只取下一筆命令。超過 775 列後維持最後一筆。開始新回合必須再次呼叫 `reset()`。

### 側倒成屋後，速度會改變 v4 的訓練嗎？

**既有權重不受這批末速影響。** [資料讀取與擬合](../../scripts/advanced/house_visual_il.py)從前視首圖取得像素座標，從 `action` 取得逐步示範目標，使用回合與影格索引對齊。物件線速及 Rollout 成敗都沒有進入 `fit`。用同一批 55 × 775 × 8 示範重算，12 個模型欄位和本次凍結版逐值完全相同。這只驗證原模型，不預測改用其他示範重新訓練的效果。

接續上方重訓指令，將 `model` 換成實際的凍結版目錄。比較解開後的陣列，避免 ZIP 包裝差異影響核對。

```python
import numpy as np

with np.load("model/model.npz", allow_pickle=False) as frozen, np.load(
    "outputs/advanced/reproduction/v4/model.npz", allow_pickle=False
) as refit:
    assert set(frozen.files) == set(refit.files)
    assert all(np.array_equal(frozen[k], refit[k]) for k in frozen.files)
```

**下次錄製有兩個影響。** [示範產生器](../../scripts/datagen/generate.py)經由[任務成功檢查](../../packages/simulator/src/simulator/datagen/state_machine/house_assembly.py)決定收錄哪些回合，速度可能間接影響選樣。分析成屋時可將[撤手後持續承重](../../scripts/diagnostics/house_righting/completion.py)與[含速度的原判定](../../packages/simulator/src/simulator/tasks/house_assembly/success.py)並列，兩者都保留。

此外，原 55 筆示範全部在從零起算的第 215、640 列切換夾爪。[側倒實測](../../scripts/diagnostics/house_righting/rollout.py)先有 440 步扶正，接續抓放最多執行 760 步。第 1,178 步結束的回合只執行了 738 列抓放命令，存檔中的 775 列計畫仍有 37 列未執行。有些抓姿還會預先收爪。若要再訓練，須把扶正與抓放分段，核對實際動作和相位，排除未執行的計畫尾段，並重新劃分示範與評測資料。不能直接將這批評測回合併入既有 775 列的訓練集。

## 開發集實測與接觸診斷

下列評測沿用[既有模擬環境](reproducibility-checklist.md)。只有第一行和第四行的命令需要 Isaac Sim。完整開發證據會保存兩台相機的所有新幀，需預留足夠空間。

```powershell
python -B scripts/advanced/eval_house_visual_il.py --headless --enable_cameras --device cuda:0 --policy vision --model-dir "$out/v4" --out-dir "$out/dev-v4"
python -B scripts/advanced/verify_house_visual_il.py --version 4 --model-dir "$out/v4" --reference-dir "$out/dev-v4"
python -B scripts/advanced/audit_house_visual_il.py --model-dir "$out/v4" --run-dir "$out/dev-v4" --out "$out/rollout-audit-v4.json"
python -B scripts/diagnostics/house_visual_contact.py --run --headless --enable_cameras --device cuda:0 --version 4 --model-dir "$out/v4" --reference-dir "$out/dev-v4" --case-set all --out-dir "$out/contact-v4"
python -B scripts/diagnostics/house_visual_contact.py --version 4 --model-dir "$out/v4" --reference-dir "$out/dev-v4" --case-set all --audit-dir "$out/contact-v4" --report "$out/contact-audit-v4.json"
```

第二行逐回合核對首圖、起步、每步推論時序及每列命令。報告 `identical_cases` 是命令逐位元相同的回合數。另列最大絕對差，超過 3×10⁻⁶ 就拒絕通過。第三行執行[完整影像與物理證據驗收](../../scripts/advanced/audit_house_visual_il.py)。

[接觸診斷](../../scripts/diagnostics/house_visual_contact.py)的 `first`、`anchors`、`all` 分別選開發第一例、四類首例及全部 20 例。每回合重設後只執行前 230 步。預設以原始八維命令重播，同時計算新首圖的預測差異。加上 `--mode live` 才會實際執行新首圖推論的命令。兩種結果皆獨立列為診斷，不進入任務完成率分母。

接觸讀值涵蓋每個剛體連桿對桌面、兩物件、後牆及其他連桿的法向力，另存兩指對桌的接觸點與分離距離。用原有反向手指對屋頂通道做交叉核對。需分開檢查實測關節與速度差、接觸力和正控制。第 145～170 步的 J7 重現只代表該段速度讀值吻合，不能憑此判斷是否碰桌。前 230 步沒有碰撞也不能推論後續搬運安全。

## 從原始軌跡查放手品質

在同一台機器上先用 v3 與 v4 各跑完整開發集和影像驗證。用相同命名規則保存 `dev-v3` 與 `rollout-audit-v3.json`。以下[診斷](../../scripts/diagnostics/house_release_check.py)核對凍結權重、評測來源、逐案軌跡和完整驗證結果。兩組的模型權重須分別符合本次凍結的 v3 與 v4，不能只看檔名。需保留每批原始紀錄及稽核檔，Git 內的 [CSV](evidence/release-summary.csv) 只供查閱。其他機器可改用 `--host cloud` 分開輸出。

```powershell
python -B scripts/diagnostics/house_release_check.py --reference-dir "$out/dev-v3" --audit "$out/rollout-audit-v3.json" --host local --reference-dir "$out/dev-v4" --audit "$out/rollout-audit-v4.json" --host local --out "$out/release-local.csv"
```
