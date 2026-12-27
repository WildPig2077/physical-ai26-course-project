# T039｜積木入盒離線評估

[程式](../../scripts/analysis/toy_blocks_metrics.py) · [合成測試](../../tests/test_toy_blocks_metrics.py) · [T004 逐次紀錄](attempt-record-contract.md) · [T005 驗收矩陣第 7 節](validation-matrix.md) · [實驗流程第 5 節](experiment-protocol.md)

## 用途

**課程與官方程式**　作業 §5.3、§5.7、§5.8 要求評測及分析。[公開 Rollout](../../scripts/rollout.py)在 60 秒內三顆同時達標算成功，同步逾時以成功優先。公開成績仍抄錄原始輸出。

**本組工作**　T039 接受單批或兩批整理好的紀錄，提供可重算的個別統計及配對差。輸入使用下列固定步長的分析格式。T040 再接錄製與 Rollout 日誌，T041 再用小批交接資料驗證並決定流暢度算法。此處不改官方評分、不向模型輸入分析資料。

## 執行

在專案根目錄使用 Python 3.10 或 3.11 和 NumPy，測試另需 pytest。

```shell
python -m pytest -q tests/test_toy_blocks_metrics.py
python scripts/analysis/toy_blocks_metrics.py student.json
python scripts/analysis/toy_blocks_metrics.py student.json teacher.json
```

Python 也可直接呼叫 `from scripts.analysis.toy_blocks_metrics import evaluate` 後使用 `evaluate(a, b)`。每份輸入對應同一版本、種子與評測類別。按這些條件分表後再比較。第一份為甲，第二份為乙，差值一律甲減乙。只有一份輸入時省略配對結果。

## 輸入與輸出

以下是合成計數例，可另存成單批 JSON。成功後的逐步軌跡故意缺漏，兩項流暢度均無法計算。

```json
{
  "planned": 4,
  "attempts": [
    {"run_id":"demo","episode":0,"attempt_status":"succeeded","start_step":10,"first_success_step":18,"end_step":21,"step_dt_s":0.25},
    {"run_id":"demo","episode":1,"attempt_status":"failed","end_reason":"timeout"},
    {"run_id":"demo","episode":2,"attempt_status":"aborted","end_reason":"manual"}
  ]
}
```

預期 R=4、S=1、F=1、A=1、缺失 1。自主成功率 50%，依公開分母試算 25%，完成時間中位數 2 秒。這是合成結果。JSON 中 `null` 代表 N/A，真實的零保留為數字 0。

| 項目與來源 | 本組計算和單位 | 缺測處理 |
|---|---|---|
| 自主 `success_rate` | S/(S+F)，比例 0 到 1 | 中止 A 與缺失另列，零分母為 N/A |
| 公開公式 `public_formula_rate` | S/R，比例 0 到 1。R 取 `planned` | R 為零時 N/A。缺失為 R−S−F−A，含整筆未記錄的 `unlogged` |
| `completion_s` | 成功回合的 (首次達標步−reset 完成步) × 控制步長，秒。包含等待 | 無可靠起訖或步長時保留成敗 |
| 候選 `rms_jerk_rad_s3` | 依現行驗收矩陣，七軸實測速度二階差分除以步長平方，對所有軸與差分樣本取均方根，rad/s³ | 少於 3 筆或速度缺測時 N/A |
| 候選 `integrated_jerk_rad_s2` | 本組實驗提案，七軸實測角度三階差分除以步長三次方，各時點取七軸均方根後乘步長加總，rad/s² | 少於 4 筆或角度缺測時 N/A |

每項獨立輸出中位數及有效筆數 `n`。兩種 Jerk 都用 float64 差分，越低越平順。保留接觸、等待與停頓，不濾波、不加權、不做時間或位移正規化。成功率、時間與流暢度分列。

### 每筆嘗試

- 錄製沿用 [T004](attempt-record-contract.md) 的 `run_id + round_id + env_id`，省略 `episode`。Rollout 用 `run_id + episode`，省略 `round_id`。各序號從 0 起。Rollout 可保留 `env_id` 追查環境，同一批的 `episode` 仍須跨環境唯一。
- 每份輸入中，同一 `run_id` 只用一種回查鍵。若同一筆出現 `episode` 和 `round_id`（即使其一為 `null`）、同一 `run_id` 跨筆混用兩種鍵或有重複鍵，程式會報錯，停止計分。例如同一輪同一環境被記成一成一敗，填不同的 `episode` 也不能算成兩次。超過預定數、矛盾成功步號及未定義狀態同樣須回查原始資料。
- `attempt_status` 由 US1 依首次達標證據提供。`succeeded`、`failed`、`aborted` 對應 S、F、A，`unknown`、`running`、`not_run`、缺值列入缺失。逾時才入盒記失敗，只有成功可填 `first_success_step`。達標後滑出或停止仍保留首次成功。結尾判定、寫入與採用不參與計分。
- `step_dt_s` 為模擬秒／控制步，等於物理步長乘 decimation。`trace` 是該次嘗試專屬陣列，從 reset 完成讀值開始，後續各步取物理更新後、自動重設前的讀值。每筆含整數 `step`、模擬秒 `sim_time_s` 及 J1 到 J7 的 `joint_pos`（rad）、`joint_vel`（rad/s）兩個七元素陣列。夾爪和命令排除在差分外。
- 只截到首次達標，須有連續步號和等間隔時間戳。缺步、跨回合（中途 `reset=true` 或註明的嘗試鍵不符）及截斷會使兩種 Jerk 缺測。逐筆輸出 `missing_reasons`。可從原始紀錄追查缺漏，不拼接下一回合。

### 配對條件

同一批的 `case_id + repeat_id` 須唯一，兩邊的識別碼型別一致。只配對雙方都具 S 或 F 且下列條件吻合的回合。鍵缺漏、重複、缺少對照或條件不符仍保留各方結果，在 `attempts[].unpaired` 說明。未配對數只計有列的紀錄。

- `instruction` 為實際文字。`physics_version` 與 `control_version` 須指向核對過的任務、資產、物理與共同控制配置，策略版本另留在批次紀錄。兩邊 `step_dt_s` 須相同。光照 `lighting` 以光源名對應 [強度, 色溫 K]，沿用[環境讀值](../../packages/simulator/src/simulator/utils/scene_factors.py)。
- `reset` 只用實際初態。`joint_pos`、`joint_vel` 各含七軸與兩指共九值。三顆 `green_block`、`blue_block`、`red_block` 及 `storage_box` 各存 13 值，依序為環境局部 XYZ（m）、單位四元數 wxyz、線速度（m/s）、角速度（rad/s）。四元數整體反號視為同一朝向。
- 預設逐值相同。若已事前指定容差，`--position-atol-m` 只放寬每件物體的 XYZ 歐氏距離。容差會寫入結果，正式值留待 T032。途中盒位移不回寫初態。
- `paired` 列 SS、SF、FS、FF 及總對數 P。成功率配對差為 100 × (SF−FS)/P 個百分點，包含雙敗。時間與兩種 Jerk 各限 SS 且該項兩邊都有值，先逐對相減，再取中位數。`pairs` 保留逐對差值，`deltas` 列中位數和有效對數。

## 驗證範圍

[合成案例](../../tests/test_toy_blocks_metrics.py)用三次角度及二次速度曲線驗算已知 Jerk，另查靜止、等速、急停、60 秒界線、多環境錯開結束、資料缺漏、打亂順序及初態不符。這些測試驗證計算邏輯，無法決定教師和學生的實際表現、重播次數或統計顯著性。
