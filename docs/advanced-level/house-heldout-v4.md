# 直立堆疊保留集｜VisualIL v4

**固定朝向、兩顆積木起始 XY 變動。** 本機一批 30/30 達標（100%），每題末 30 步均持續支撐，無缺測或逾時。起步和學生動作期間未量得後牆接觸力。原先的中斷批次另列，不與此批合計。

課程 §2.2、§6.4 要求自訂任務及資料驗證。以下數值、切分和門檻是本組的設計。首張前視 RGB 和起步關節用於產生動作序列，之後開迴路執行，手腕相機留作驗收。沿用 55 筆右側示範的 v4，配置凍結後只作單模型量測。原評測器的 `rankable=false` 保留，不用於模型排名。

| 本組抽樣類別 | 案例數 | 原判定成功 | 末 30 步均支撐 | 兩軸均覆蓋 |
|---|---:|---:|---:|---:|
| 右側 | 9 | 9 | 9 | 9 |
| 左側 | 9 | 9 | 9 | 0 |
| 對角組合 | 6 | 6 | 6 | 2 |
| 範圍外 | 6 | 6 | 6 | 0 |

**量測口徑。** 五步暖機後開始計時，60 Hz 物理與控制、30 Hz 雙相機、FXAA、20 秒上限。沿用本組的幾何、姿態、開爪、撤手和兩物件線速嚴格低於 15 mm/s 的連續 30 步判準。成功 30 題的完成時間中位數 12.300 秒，平面中心誤差中位數 5.646 mm，七軸累積 Jerk 中位數 38.098 rad/s²。時間與 Jerk 均從第一個命令前算到首次達標，暖機另計。

**雙軸驗證。** 55 筆示範按第 0 列根節點分格，綠橋和紅頂各 4/8 格達每格 4 筆，紅頂減綠橋的相對位置有 4/8 格達每格 6 筆。三個格網都有缺口。按每題起步後、發動命令前量得的根節點分格，絕對位置已覆蓋的成功數／題數為 11/11，相對位置為 16/16。兩軸均覆蓋為 11/11，至少一軸未覆蓋為 19/19。這些結果僅代表指定案例。雙物件 XY 距離取兩者較大值，在 55 × 30 個示範對案例組合中最小 22.316 mm，未觸及本組 10 mm 近重複門檻。

**同機重測。** 中斷批的已完成部分為 17/18，完整新批前 18 題為 18/18。相同起步狀態指紋 18/18，前視首圖逐像素相同 0/18，成敗一致 17/18。兩次都沒有因結果調整模型或判定。保留集現已曝光，不能再稱未使用。

第 13 號 `held_gap_closure_left_04` 舊批第 1,200 步逾時，末 30 步均有支撐，但屋頂有 10 步達到或超過 15 mm/s，最高 16.554 mm/s。新批第 738 步成功，末 30 步屋頂最高 7.435 mm/s。兩批共用前綴的關節目標最大絕對差為 0.0001483 rad。

**回查。** 執行來源為 `0805752f0620` 加上 `--cases` 選擇參數，評測腳本雜湊 `1f165e9258c6`，模型 `db42e1aff668`，切分 `6a0283b14fc6`。固定 `heldout_cases.json`、種子 20261229、清單原序。已重算 22,139 步的原成功判定、回讀 22,198 張雙鏡新幀，以首圖與起步關節還原命令後 30/30 題逐位元一致，最大絕對差 0。

[逐題表](evidence/heldout-v4-episodes.csv) · [完整稽核摘要](evidence/heldout-v4-summary.json) · [與中斷批次逐題比對](evidence/heldout-v4-overlap.json) · [重現清單](reproducibility-checklist.md)

## 重現

從專案根目錄執行。以下 PowerShell 範例假設 `$sim` 指向已備妥 Isaac Sim 5.1.0 與 Isaac Lab 的 Python，`$cpu` 是已安裝本專案資料驗證套件、NumPy、PyArrow 與 Pillow 的 Python。先準備含 `model.npz` 的 `$model` 目錄與原始 55 筆資料集 `$data`。輸出使用新目錄，預留至少 35 GB，保留每一回合，不從中斷處拼接。

```powershell
$out = 'outputs/advanced/heldout-reproduction'
$cases = 'docs/advanced-level/splits/heldout_cases.json'
$spec = @('docs/advanced-level/specs/object_pose.ttl', 'docs/advanced-level/specs/relative_pose.ttl')
$store = "$out/stores/house_assembly_iter1"
& $sim -B scripts/advanced/eval_house_visual_il.py --policy vision --model-dir $model --out-dir "$out/run" --cases $cases --action-horizon 1 --headless --device cuda:0 --enable_cameras "--kit_args=--/app/vulkan=false --d3d12 --/renderer/multiGpu/enabled=false"
& $cpu -B scripts/store.py ingest --dataset $data --task HCIS-HouseAssembly-SingleArm-v0 --stores "$out/stores"
& $cpu -B scripts/store.py verify --store $store --spec @spec --format text --no-figures --json "$out/verify.json"
& $cpu -B scripts/store.py compare --store $store --spec @spec --rollout-log "$out/run/rollout.jsonl" --format text --no-save --no-figures --json "$out/compare.json"
& $cpu -B -m scripts.advanced.house_heldout_results --run-dir "$out/run" --model-dir $model --dataset $data --verify "$out/verify.json" --compare "$out/compare.json" --out-dir "$out/audit"
```

在這份資料上，`verify` 應回傳 1。兩個檢查的錯誤和警告應為空，絕對位置有 8 格、相對位置有 4 格未達門檻。完整批次的 `summary.json` 需有 `complete=true`、`valid_cases=30`，缺測與無效題皆為 0。最後一步另外從逐步量測、雙相機影像、實際命令和原始示範逐案複核。若未通過，保留診斷並停止引用該批結果。


## 同一個末段視窗的速度門檻敏感度

對[直立保留集 30 筆](evidence/heldout-v4-episodes.csv)的末 30 物理步，取紅頂與綠橋各自的線速峰值，再取兩者較大值。原本嚴格小於 15 mm/s 的有 30/30，若事後改用 10 mm/s 則剩 23/30。紅頂最高 13.384 mm/s，綠橋最高 2.764 mm/s。這是對停止當下的視窗換算，控制器若繼續執行可能稍後達標，不能寫成改規則後有 7 題逾時。報告第 10 頁仍使用原本 15 mm/s 的成績。

- 兩物件各自的速度上限把半秒內的路徑長限制在約 7.5 mm 以內。這只是速度上界，不代表實際位移或接觸品質。另以末段接觸力核對是否真正持續承重。
- 橋面沿跨度長 64.26 mm，沿厚度只有 38.55 mm，因此厚度方向採較窄的中心容差。15 與 12 mm 是團隊採用的置中條件，無法單憑尺寸推導為唯一穩固解。角度與撤手門檻也屬工程設定，未經真機校準。
