# T040｜積木 Rollout 與教師端獨立量測

[工作分工](tasks.md#a-工程環境與對齊) · [驗收矩陣第 7 節](validation-matrix.md#7-共用四事件指標配對與量測自測t039-至-t041) · [Rollout 量測](../../packages/simulator/src/simulator/utils/toy_blocks_measurements.py) · [教師端量測](../../packages/simulator/src/simulator/utils/toy_blocks_teacher_measurements.py) · [離線轉換](../../scripts/analysis/toy_blocks_teacher_batch.py)

## 課程與官方程式

作業 §5.3、§5.7、§5.8 的評測與分析沿用[公開積木場景](../../eval/toy_blocks_collection_eval.py)與 [Rollout](../../scripts/rollout.py)。上限 60 秒，三顆同時符合盒內判定即成功，同一步逾時仍算成功。公開成功率為成功數除以預定回合數，保留原始輸出。以下量測為本組選用功能，預設關閉。

## 本組如何記錄 Rollout

| 要核對的問題 | 本組做法 |
|---|---|
| 從哪一刻計時？ | 每輪實際 `env.reset()` 完成為第 0 步。第一輪在載入策略前取樣，不多做一次 reset。第 k 步記錄第 k 次 `env.step()` 後的狀態，模擬秒數為 k × `env.step_dt`，包括等待。 |
| 怎麼保留最後一筆？ | Isaac Lab 可能在 `step()` 回傳前重設環境。透過 `record_pre_reset` 複製物理更新後、重設前的狀態，核對步號和結束環境。收到達標或逾時訊號卻缺少該筆時停止並報錯。 |
| 平行環境如何分開？ | 每個 `env_id` 只記首次結束，後續自動重開的動作不再寫入。手動重設或正常關閉只把未結束者列為中止。末輪僅計剩餘名額，不等未計分的環境。 |
| 怎麼交給 T039？ | 每輪結束寫出各回合軌跡及 [v1 日誌](../../packages/simulator/src/simulator/utils/rollout_log.py)，正常退出時匯出 `batch.json`。預定但未開始的名額保留在 `planned`。程式被強制終止時可能只留下先前輪次，不能視為完整批次。 |

本組在教師與 Rollout 的每個控制步保存七軸實測角度（rad）與速度（rad/s）、雙指位置（m）與速度（m/s）、三顆積木及收納盒相對環境原點的根位姿（m、四元數 wxyz）。`objects` 保留七維位姿，`object_velocities` 按相同物件名保存世界座標軸下的線速度 XYZ（m/s）與角速度 XYZ（rad/s）。每筆共 2 × 9 + 4 × (7 + 6) = 70 個狀態值。舊軌跡缺少的速度不補零。第 0 步的動作為 `null`，第 k 步的八維命令來自上一步觀測。兩項 Jerk 只用七軸實測訊號。策略輸入維持雙相機、九個關節位置及任務文字。

教師量測或批次有提供物理步長時，轉換器核對 `physics_steps_per_control = step_dt_s / physics_dt_s` 為正整數。兩個步長均以秒計。若物理 120 Hz、控制 60 Hz，則每兩個物理步只留一筆狀態。這是合成測試條件，未觀測的中間物理步不能計入 T023 的完整逐步軌跡。

## Rollout 使用方式

在專案根目錄依[原有啟動方式](../rollout.md)加上 `--toy_blocks_measurements plan.json`。下列為兩個環境、三次嘗試的範例。使用時換成實際 checkpoint 路徑與核對過的物理、控制版本。

```json
{
  "run_id": "student-check-01",
  "physics_version": "example-scene-v1",
  "control_version": "example-control-v1",
  "cases": [
    {"case_id": "A", "repeat_id": 0},
    {"case_id": "B", "repeat_id": 0},
    {"case_id": "C", "repeat_id": 0}
  ]
}
```

```shell
python scripts/rollout.py --task eval/toy_blocks_collection_eval.py --enable_cameras --headless --policy_type lerobot-act --policy_checkpoint_path path/to/checkpoint --num_envs 2 --eval_rounds 3 --seed 17 --toy_blocks_measurements plan.json
```

- 每批使用新的 `run_id`，依日誌的 `episode` 順序填入與正整數 `--eval_rounds` 等量的案例。批內 `case_id + repeat_id` 不可重複。案例只標記嘗試，擺位仍由任務產生。
- 輸出在 `outputs/rollout/<run_id>/`。原有讀取器可直接讀 `rollout.jsonl`。新增的 `measurement.trace_ref` 是相對於日誌的獨立軌跡路徑。未啟用時沿用 `outputs/rollout/<timestamp>.jsonl`。
- 在同一工作樹執行 [T039 評估程式](../../scripts/analysis/toy_blocks_metrics.py)的單批命令 `python scripts/analysis/toy_blocks_metrics.py outputs/rollout/student-check-01/batch.json`。第二個參數可傳對照批次，依[實驗流程第 5.3 節](experiment-protocol.md)核對實際初值、光照、指令與版本。差值方向與缺測規則見 [T039 離線評估](toy-blocks-metrics.md)。

**配對時的旋轉。** 公開設定含 `(0.707, 0, 0, 0.707)`，實測長度約 0.999849，直接傳入會被 T039 拒絕。原值保留於 `trace[0].objects`。僅配對欄位 `reset` 在長度偏差 ≤ 0.001 時轉為單位四元數。此界限來自四個分量各四捨五入至三位小數的最大合成誤差 √4 × 0.0005。超界保留原值交由 T039 排除。位置、速度、模擬設定與配對容差均不變。教師端將原始量測保留至離線轉換，屆時套用相同換算。

## 教師端如何記錄與轉換

目前的[獨立量測模組](../../packages/simulator/src/simulator/utils/toy_blocks_teacher_measurements.py)只在診斷程式呼叫。正式錄製入口、教師策略和 LeRobot 寫入流程維持原樣。

1. 關閉自動重設的環境完成 reset 後呼叫 `begin`。記錄七軸、雙指及四個物件的實際初態，包含收納盒線速度與角速度。每個環境有獨立的[計時器](../../packages/simulator/src/simulator/utils/toy_blocks_clock.py)。
2. 每次控制更新後、重設前呼叫 `after_step`，傳入八維命令與各環境當步三顆是否同時入盒。無論錄製端略過前五步，或依 [#17 的 D 組提案](https://github.com/WildPig2077/physical-ai26-course-project/issues/17#issuecomment-8122667013) 從第一步保存，計時都從重設完成開始，包含等待。入盒後滑出仍保留首次達標步。若達標前有未觀測的判定，保留已知成功，首次時間留空。
3. 每個環境實際結束時呼叫 `finish`，必要時標明中斷。最後用 `export` 匯出 `evidence.json`。軌跡保留至各自結束，T039 只取第 0 步至首次達標步計算成功回合的時間與兩項 Jerk。
4. [離線轉換器](../../scripts/analysis/toy_blocks_teacher_batch.py)依 `run_id + round_id + env_id` 合併 T004 格式的 `batch.json`、`attempts.csv`、`scenes.jsonl` 與獨立證據。若未量測首次達標，不從結尾旗標或資料集寫入狀態推算。正式錄製仍須先完成 T012 對帳。

**先檢查來源，再合併獨立證據。** 若原始紀錄同時標為失敗或中止且填有首次達標步，拒絕轉換，即使外部證據也記錄同一步。若中止列未記首次達標，獨立量測能證明先達標、後中斷，仍依首次達標計分。兩份紀錄中同時提供的完整關節與物件初態須一致，旋轉接受同值反號的四元數。缺少配對所需的積木初態時，保留單批結果並排除該配對。

**與 #53 待確認的判定。** 只讀 CSV 時，第 0 步達標仍依原紀錄計 0 秒並警示。獨立計時器從第 1 步開始觀測，兩份達標結果或步數矛盾時拒收。原始中止列若有完整獨立量測證明已逾時且未達標，依量測記失敗並警示，保留原始 `end_reason`。人工放棄是否算中止仍待約定。這些警示需回查後再用於正式比較。

轉換器將 T039 輸入寫到標準輸出。下例將 `T040-60s-diagnostics.zip` 解壓到專案的 `outputs/t040/`，保留包內 `long/` 子目錄。其中 `fixture/` 由獨立觀測建立，只用來測試讀取。預定嘗試數 6 包含中止案，這個數字隨批次調整。

```shell
python scripts/analysis/toy_blocks_teacher_batch.py outputs/t040/long/fixture --planned 6 --evidence outputs/t040/long/teacher_on/evidence/teacher_on/evidence.json
```

## 60 秒長測與開關對照

**本組診斷條件**　基底 `ace4794` 加本次量測程式，T039 `98eaf53`。Isaac Sim 5.1.0、Isaac Lab `4df6560`、RTX 5070 Ti Laptop、兩台 640 × 480 相機、seed 17、三個平行環境。公開場景讀回每步 1/60 秒，3,600 步為 60 秒。固定八維命令，在指定步直接移動積木，讓原有入盒判定產生事件。Rollout 保留自動終止和重設。教師側診斷關閉自動終止，逐步呼叫同一判定函式，才能觀測達標後移出及超時一個步長的情況。未執行教師抓放或學生推論。

| 本組安排（環境編號從 0 起） | 教師端獨立量測實得結果 | Rollout 實得結果 |
|---|---|---|
| 第一輪，環境 0 在第 3,600 步入盒 | 成功，60 秒 | 同一步達標與逾時，記成功，60 秒 |
| 第一輪，環境 1 在時限內未入盒 | 額外走到第 3,601 步才入盒，記失敗 | 第 3,600 步逾時，記失敗 |
| 第一輪，環境 2 在第 900 步入盒 | 第 901 步移出，第 903 步結束，仍計 15 秒 | 第 900 步成功，自動重設後 2,700 步全數排除 |
| 第二輪，僅測教師側 | 環境 0 第 3 步達標後移出並中斷，記 0.05 秒。環境 1 第 5 步中斷，未達標。環境 2 第 9 步達標，記 0.15 秒 | 無對照，三筆都不配對 |

**跨端核對**　教師端 6 筆讀回 4 成功、1 失敗、1 中止。將情境和證據倒序後依識別鍵轉換，結果相同。第一輪按 `case_id + repeat_id` 配對，初始位置容差 0 m，另外比對關節、四物件初態、光照、指令、步長與版本。3 對全部符合，2 對雙成功、1 對雙失敗。共同時窗 8,103 筆狀態逐筆一致。雙成功的兩對各自完成時間、速度 RMS Jerk、角度累積 Jerk 差值都是 0。雙失敗的時間及兩項 Jerk 留空。

**起步限制**　第一步 J3 在三個環境各移動約 −2.730°、−1.866°、−2.730°，本次同一環境的兩側讀值相同。其他配置曾出現的[起步差異 #19](https://github.com/WildPig2077/physical-ai26-course-project/issues/19)仍須追蹤。這項測試也未檢查相機影格同步。

| 各端開關對照（本機各跑一次） | 完整狀態一致筆數，含第 0 步 | 八維命令一致筆數 | 關閉 → 開啟，含寫檔（秒） | 開啟後輸出（MB） |
|---|---:|---:|---:|---:|
| Rollout，3,600 步 | 8,103 / 8,103 | 8,100 / 8,100 | 99.133 → 101.995（+2.89%） | 21.62 |
| 教師端，3,601 + 12 步 | 8,139 / 8,139 | 8,133 / 8,133 | 96.212 → 95.878（−0.35%） | 22.02 |

開關兩組均有獨立觀測，逐環境比對到各自的結束步（含末筆）。Rollout 原有 3 筆日誌欄位皆相同。耗時排除啟動、初始重設與診斷陣列寫入，差異為（開啟 − 關閉）÷ 關閉 × 100%。每種條件只跑一次，無法據此推論長期效能或加速。輸出含個別軌跡及彙整檔，1 MB 為 1,000,000 bytes，不含相機影像。

## 先前短測與末輪驗證

Isaac Sim 5.1.0，Isaac Lab `4df6560`，雙相機 640 × 480，兩個環境，種子 17。診斷將上限縮至 0.20 秒（12 個控制步），使用固定八維命令序列並在指定步將積木放入盒內以觸發真實終止判定。逐筆比對 reset 回傳、一般步回傳和自動重設入口 `_reset_idx` 的獨立讀值。本測試只驗證量測流程，未評估抓取能力。

| 測試場景 | 本機實測結束步與狀態 | 關節與物件狀態吻合筆數，含第 0 步 |
|---|---|---|
| 積木任務 | 第 5 步成功、第 12 步逾時，末輪僅一個計分環境，第 8 步成功 | 28 / 28 |
| 公開評測場景 | 第 5 步成功、第 12 步逾時，下一輪第 5 步成功、另一環境第 7 步中止，末輪第 12 步同時達標與逾時，算成功 | 46 / 46 |

- **起點與末筆。** 上表按各場景最後一次執行計數。7 次自動重設後，`step()` 回傳時的步號都已歸零。以回傳後的角度代替重設前末筆，七軸中最大的絕對偏差為 0.212 至 0.322 rad。
- **T039 重算。** 各場景獨立跑兩次，兩批間分別配對 3 / 3 和 4 / 4 筆有效結果，中止不配對。各場景雙成功配對（2 對、3 對）的完成秒數、RMS Jerk 及累積 Jerk 差值中位數均為 0。另以自身為對照，每批只改一筆收納盒初始 X（+1 cm），皆只排除該筆。
- **量測開關。** 公開場景另關閉量測重跑，原有 5 / 5 筆回合欄位及 73 / 73 筆獨立觀測一致。這裡計入兩環境的 reset、結束前與回傳後觀測，包括未計分的環境，與上表軌跡筆數分開計算。

## 回歸與待驗收

在專案根目錄使用具備 PyTorch 與測試相依套件的環境，依序執行 T040 與 T039 測試。兩組測試共用同一工作樹。

```shell
python -m pytest -q tests/test_toy_blocks_clock.py tests/test_toy_blocks_measurements.py tests/test_toy_blocks_teacher_batch.py tests/test_toy_blocks_teacher_measurements.py tests/test_rollout_comparison.py tests/test_rollout_wiring.py tests/test_toy_blocks_success.py
python -m pytest -q tests/test_toy_blocks_metrics.py
```

要重算[原始診斷包](https://github.com/WildPig2077/physical-ai26-course-project/releases/tag/t040-60s-aa00332)的跨端結果，依上方說明解壓後執行下列命令。第一份輸入是教師端，第二份是 Rollout。與 `long/fixture/cli-evaluation.json` 核對，預期 3 對配對成功，其中 2 對雙成功、1 對雙失敗。雙成功的兩對完成時間及兩項 Jerk 差值均為 0。

```shell
python scripts/analysis/toy_blocks_metrics.py outputs/t040/long/fixture/teacher-t039.json outputs/t040/long/on/outputs/rollout/on/batch.json
```

**正式整合仍待驗收。** [PR #44](https://github.com/WildPig2077/physical-ai26-course-project/pull/44) 已合併。接入正式錄製入口後，核對實際錄製的逐次紀錄、每個環境的結束原因、重設與首次達標步、盒子初速及獨立軌跡。用同情境回讀 T039，另驗缺測與中止，確認分析真值未進入策略。T040 保持未完成，流暢度選用留給 T041。
