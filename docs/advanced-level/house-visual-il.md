# House Assembly｜VisualIL 的使用與重現

課程《Robot Learning from Evaluation Feedback》§2.2、§6 允許進階自訂任務與學習方法。以下三版解碼、控制頻率與驗收方式均為本組在[固定朝向堆疊任務](house-assembly-protocol.md)的設計。這份說明不涵蓋隨機轉向與扶正。

## 如何選版

[共用訓練與推論程式](../../scripts/advanced/house_visual_il.py)預設訓練 **v1**。要採用 **v3**，訓練時指定 `--version 3`，評測時明確傳入 v3 的權重目錄。載入器依 NPZ 內的版本選擇解碼，不依檔名猜測。需要鎖版可用 `VisualIL(path, expected_version=3)`。

| 本組版本 | 對同一份示範的處理 | 凍結權重 SHA-256 前 12 碼 |
|---|---|---|
| v1 | 學習手掌位姿並經逆運動學轉回七個關節角目標 | `4e2761731da8` |
| v2 | 在起步及開合事件附近保留原命令，其餘使用標準差 4 步的對稱高斯平滑 | `6dccbc066501` |
| v3 | 沿用 v2 擬合係數，調整閉爪前手掌下降高度。閉爪命令起與同輸入 v2 完全相同 | `dc27c9320f8a` |

三版都以 60 Hz 每步輸出一筆八維命令，包含七軸絕對角度目標（rad）及二值夾爪命令（+1 開、−1 關）。模型只在起步讀取前視 RGB 和自身關節。**中途沒有視覺修正**。介面保留腕部參數，但本模型沒有使用腕部影像、物件真值、教師階段或案例編號。

## 如何從示範產生命令

本組原始訓練批次含 55 回合，每回合 775 列，共 42,625 列。前視首圖取兩個色塊中心。以示範命令經順向運動學得到的抓取及放置手掌 XY 為目標，分別擬合紅屋頂及綠橋的影像座標投影，再回歸各時間步的平移量。手掌高度、旋轉、關節參考與夾爪開合皆自示範統計。起步從本次實測關節角銜接示範後段。

此批命令由第 0 列開始，第 215 列閉爪，第 640 列重新開爪，分別對應執行後第 216 與 641 步。實際指距達標與解除接觸的時間要看物理紀錄。v3 在第 107 列到 215 列之間，以 $10t^3-15t^4+6t^5$ 內插手掌在機械臂底座座標的高度，$t$ 是區間內正規化時間。重新解算中間各列的關節目標並平滑，再保留從第 215 列開始的 v2 命令。早期軌跡會影響後續物理狀態，不能據此推定實際抓取結果相同。

## 重訓與離線核對

在專案根目錄執行。純推論只需 Python 與 NumPy。重訓需 PyArrow、PyAV，回讀開發證據另需 Pillow。以下 PowerShell 範例假定已備妥本組單分片、等長、前視影片標記為 60 fps 的 LeRobot 資料。相機採樣為 30 Hz，60 fps 時間軸會重複影格。輸出目錄請選新路徑。

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$data = 'datasets/local/house_assembly_iter1'
$out = 'outputs/advanced/reproduction'
foreach ($v in 1, 2, 3) {
    python -B scripts/advanced/house_visual_il.py --dataset $data --version $v --out "$out/v$v"
}
python -B -m pytest -q -p no:cacheprovider tests/test_house_visual_il.py
```

各版輸出 `model.npz` 與 `training.json`。後者保存資料來源、程式與模型雜湊、事件列及訓練集擬合誤差。雜湊受 NumPy 版本、平台整數型別和數值函式庫影響。應分開報告權重檔一致與推論命令一致。

若已取得本組另行提供的 v3 可攜包，在專案根目錄用[離線驗證器](../../scripts/advanced/verify_house_visual_il.py)檢查。可攜包內附凍結版程式、單一權重、載入說明與 SHA-256 清單。驗證器只允許已知的凍結程式及模型雜湊。以下第一行用合成首圖檢查所有命令和額外的待命步，第二行再比對本機重訓權重。單獨載入模型時不必提供壓縮包。

```powershell
$zip = 'house-visual-il-v3-portable.zip'
python -B scripts/advanced/verify_house_visual_il.py --version 3 --package $zip
python -B scripts/advanced/verify_house_visual_il.py --version 3 --package $zip --model-dir "$out/v3"
```

使用模型時，請在每回合重設，再以共同起步後的第一張前視 RGB（480×640×3、uint8）和九維實測關節值（七軸 rad、雙指 m）選取第一列。範例內的 `front_rgb`、`q9` 來自當次觀測。

```python
from scripts.advanced.house_visual_il import VisualIL

student = VisualIL("outputs/advanced/reproduction/v3", expected_version=3)
student.reset()
first = student.predict(front_rgb, None, q9)
second = student.predict(None, None, None)
```

每次呼叫只取下一筆命令。超過 775 列後維持最後一筆。開始新回合必須再次呼叫 `reset()`。

## 開發集實測與接觸診斷

下列評測沿用[既有模擬環境](reproducibility-checklist.md)。只有第一行和第三行的命令需要 Isaac Sim。完整開發證據會保存兩台相機的所有新幀，需預留足夠空間。

```powershell
python -B scripts/advanced/eval_house_visual_il.py --headless --enable_cameras --device cuda:0 --policy vision --model-dir "$out/v3" --out-dir "$out/dev-v3"
python -B scripts/advanced/verify_house_visual_il.py --version 3 --model-dir "$out/v3" --reference-dir "$out/dev-v3"
python -B scripts/diagnostics/house_visual_contact.py --run --headless --enable_cameras --device cuda:0 --version 3 --model-dir "$out/v3" --reference-dir "$out/dev-v3" --case-set all --out-dir "$out/contact-v3"
python -B scripts/diagnostics/house_visual_contact.py --version 3 --model-dir "$out/v3" --reference-dir "$out/dev-v3" --case-set all --audit-dir "$out/contact-v3" --report "$out/contact-audit-v3.json"
```

第二行逐回合核對首圖、起步、每步推論時序及每列命令。報告 `identical_cases` 是命令逐位元相同的回合數。另列最大絕對差，超過 3×10⁻⁶ 就拒絕通過。這項檢查不能取代[完整影像與物理證據驗收](../../scripts/advanced/audit_house_visual_il.py)。

[接觸診斷](../../scripts/diagnostics/house_visual_contact.py)的 `first`、`anchors`、`all` 分別選開發第一例、四類首例及全部 20 例。每回合重設後只執行前 230 步。預設以原始八維命令重播，同時計算新首圖的預測差異。加上 `--mode live` 才會實際執行新首圖推論的命令。兩種結果皆獨立列為診斷，不進入任務完成率分母。

接觸讀值涵蓋每個剛體連桿對桌面、兩物件、後牆及其他連桿的法向力，另存兩指對桌的接觸點與分離距離。用原有反向手指對屋頂通道做交叉核對。需分開檢查實測關節與速度差、接觸力和正控制。第 145～170 步的 J7 重現只代表該段速度讀值吻合，不能憑此判斷是否碰桌。前 230 步沒有碰撞也不能推論後續搬運安全。
