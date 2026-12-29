# House Assembly｜只移動綠橋 55 mm，學生會改變放手位置嗎？

**v2 在這四個擺位會跟著綠橋改變放手位置。** 綠橋平移 55 mm 後，夾爪重新張開時的工具中心點（TCP）沿相同方向移動的中位數是 54.28 mm。若場景仍然移橋，但只把綠橋的影像中心換回原值，TCP 在該方向的位移中位數接近 0 mm，四例都未完成堆疊。

課程《Robot Learning from Evaluation Feedback》§2.2、§6 要求說明進階自訂任務與實驗結果。以下是本組為檢查 [VisualIL v2](house-visual-il.md) 是否使用綠橋位置而設計的對照。共四組、每組三次獨立重設，12 回合均不併入示範、正式開發集分母或排名。

## 實驗設計與原始結果

從[固定開發集](splits/dev_cases.json)的四個類別各取第 00 例。依序對 `in_dist_right`、`gap_closure_left`、`diagonal_combo`、`out_of_bounds` 沿環境座標 +X、−X、+Y、−Y 各移動 55 mm。只改綠橋的位置。每組以同一父案例和種子 20261229 推導重設種子，固定紅屋頂位置、物件朝向、機械臂起步、光照、相機與指令。兩次移橋的物理重設相同。每一次的紅屋頂影像中心與機械臂初始關節值都重新量測。

| 本組條件 | 場景與模型使用的綠橋影像中心 | 成功且末 30 步有支撐 | 預測開爪 TCP 位移中位數（mm） | 實測張開 TCP 位移中位數（mm） |
|---|---|---:|---:|---:|
| `original` | 原位，使用當次首圖 | 4/4 | 基準 | 基準 |
| `moved` | 移橋，使用當次首圖 | 4/4 | 54.734 | 54.277 |
| `fixed_green` | 移橋，僅綠橋 UV 換回同組原位首圖的數值 | 0/4 | 0.000 | −0.00033 |

每組先算新位置減原位置，再與該組的移動方向單位向量作內積。四個有號投影取中位數。預測 TCP 以第 640 列開爪命令做順向運動學，從手掌沿工具軸前進 103.4 mm。命令從第 0 列算起，第 215 列閉爪、第 640 列開爪，對應第 216、641 步觀測。實際張開取曾閉合後雙指開度總和首次重新達 65 mm 的步數，本次均為第 646 步，讀取與[成功判定](../../packages/simulator/src/simulator/tasks/house_assembly/success.py)相同的 `ee_frame.end_effector`。紅、綠積木位移另依各自幾何中心計算。

本次 12 回合均未量到後牆接觸。v2 只用起步時的前視影像與自身關節值規劃整段命令。這組結果能檢查首圖的綠橋特徵是否影響放手，無法說明中途視覺修正、任意旋轉、其他模型版本或全程無碰撞。

## 如何重現

從專案根目錄執行。[單一診斷工具](../../scripts/diagnostics/house_visual_bridge.py)會讀取開發集，在未指定模式時只印出 12 例的設計。CPU 測試使用合成資料。重新執行實驗時，請先依[訓練說明](house-visual-il.md)取得 `--version 2` 權重與[模擬環境](reproducibility-checklist.md)。原始紀錄的 `model.npz` SHA-256 是 `6dccbc0665017ed1ec2a27b521ce6369b4354b89a49ce9e373da1e94c1d0eaf6`。核對已有紀錄時，權重雜湊須與當次實測相符。

```powershell
$probe = 'scripts/diagnostics/house_visual_bridge.py'
$model = 'outputs/advanced/reproduction/v2'
$trial = 'outputs/advanced/reproduction/bridge55v2'
python -B $probe
python -B -m pytest -q -p no:cacheprovider tests/test_house_visual_bridge.py
python -B $probe --run --headless --enable_cameras --device cuda:0 --model-dir $model --out-dir $trial
python -B $probe --audit-dir $trial --model-dir $model --report "$trial/bridge-audit.json"
```

只有 `--run` 會啟動 Isaac Sim。選用新目錄，預留至少 14 GB。沿用[評測器](../../scripts/advanced/eval_house_visual_il.py)的五步共同起步、FXAA、60 Hz 控制和物理、30 Hz 雙相機、20 秒上限及連續 30 步成功條件。完整驗收重讀雙相機每張新影格、實測 TCP、接觸、首圖生成的 775 列計畫與全程實際命令。原始完整驗收查過 10,728 張新影格。

若只有精簡證據，驗收時另加 `--trace-only`。仍需 `bridge_cases.json`、`bridge_summary.json`、`bridge_rollout.jsonl`、每回合兩台相機的首張 PNG、`epNNN.npz` 與 `epNNN_tcp.npz`，不需全幀 RGB 壓縮檔。此時 `all_rgb_inspected=false`。結果看 `counts` 和 `median_along_shift_mm`。若有任一回合未量到重新張開，保留缺值，不以 0 補入。
