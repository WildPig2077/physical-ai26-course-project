# 積木入盒｜八項工作的驗收細項

[工作索引](README.md) · [雙人進度圖](progress/physical-ai-execution-plan.md#分工總覽與平行依賴圖) · [KamiTing](progress/physical-ai-tasks-kamiting.md) · [WildPig2077](progress/physical-ai-tasks-wildpig2077.md) · [共用驗收矩陣](validation-matrix.md)

A–H 管理交付，原 T001–T046 各歸一處，方便查找程式路徑和驗收證據。US1–US5 沿用[驗收說明](progress/physical-ai-execution-explained.md)的實驗分類。`[P]` 表示符合前置後可平行，使用同一張 GPU 時分時實測。

| 工作 | 主責 | 檢查項 | 要交什麼 |
|---|---|---|---|
| [A 工程環境與對齊](#a-工程環境與對齊) | KamiTing | T001–T002、T005、T015–T022、T039–T040 | 可重跑的環境與一致的時序 |
| [B 資料蒐集系統](#b-資料蒐集系統) | WildPig2077 | T003–T004、T006–T014 | 每筆示範都能追到原始嘗試 |
| [C 教師最佳化](#c-教師最佳化) | WildPig2077 | T030–T031 | 可重現的抓放策略與對照 |
| [D 學生模型開發](#d-學生模型開發) | KamiTing | T027–T028 | 能讀取示範並輸出八維動作 |
| [E 小批資料交接](#e-小批資料交接) | 雙方 | T023–T026、T029、T041 | 一成一敗、八維重播與試訓 |
| [F 正式資料蒐集](#f-正式資料蒐集) | WildPig2077 | T032–T036 | 凍結資料、切分與覆蓋證據 |
| [G 學生訓練與最佳化](#g-學生訓練與最佳化) | KamiTing | T037–T038 | 固定資料的基準與單項改進 |
| [H 正式評測與交付](#h-正式評測與交付) | 雙方 | T042–T046 | 配對評測、回歸與交付報告 |

**預設勾選與證據**　T001–T002 [PR #27 已合併](https://github.com/WildPig2077/physical-ai26-course-project/pull/27)，T003 [PR #31 已合併](https://github.com/WildPig2077/physical-ai26-course-project/pull/31)，T004 [PR #32 已合併](https://github.com/WildPig2077/physical-ai26-course-project/pull/32)，T005 [PR #30 已合併](https://github.com/WildPig2077/physical-ai26-course-project/pull/30)。T006 [PR #33 原切分契約已合併](https://github.com/WildPig2077/physical-ai26-course-project/pull/33)。T006 勾選限原有切分文件。新增[盒位對照](position-sampling-proposal.md#收納盒的初始位置與途中位移)與途中恢復須另驗，未放行 T035。

**A 工程驗收（[PR #50](https://github.com/WildPig2077/physical-ai26-course-project/pull/50)）**　T015 依 [PR #12](https://github.com/WildPig2077/physical-ai26-course-project/pull/12)、[PR #44](https://github.com/WildPig2077/physical-ai26-course-project/pull/44)、[PR #48](https://github.com/WildPig2077/physical-ai26-course-project/pull/48) 與[整合版保存對帳](toy-blocks-success.md)通過。T039 依 [PR #43](https://github.com/WildPig2077/physical-ai26-course-project/pull/43) 與[共用指標測試](toy-blocks-metrics.md)通過。T016 依 [PR #16](https://github.com/WildPig2077/physical-ai26-course-project/pull/16)、[PR #48](https://github.com/WildPig2077/physical-ai26-course-project/pull/48) 與[跨回合複測](engineering-diagnostics.md#t016-cross-reset)通過控制對齊驗收。後牆接觸與起步穩定性由 T018 續驗。

**B 追蹤驗收（[PR #55](https://github.com/WildPig2077/physical-ai26-course-project/pull/55)）**　T007–T014 依 [PR #44](https://github.com/WildPig2077/physical-ai26-course-project/pull/44) 及[逐次追蹤驗收](attempt-tracking-validation.md)勾選，限已測的新建 LeRobot v3、雙環境、雙相機路徑。續錄、搬運中掉落對照及正式品質重播仍待驗。

路徑相對儲存庫根目錄，尚不存在的檔案是預定交付位置。原始紀錄依 T003 存放在本機，資料、權重及大型軌跡不提交。課程評分依[原始評測](../../eval/toy_blocks_collection_eval.py)，本組另依[實驗規格](experiment-protocol.md)核對未見位置與操作表現。

## A 工程環境與對齊

**KamiTing T001–T002、T005、T015–T018、T020–T022、T039–T040 · WildPig2077 T019**

T014 後驗 T015–T019。WildPig2077 提供 T019，KamiTing 彙整、修正與回歸。T039 已通過離線驗算，T014 和 T039 完成再接 T040。

- [x] T001 依 `AGENTS.md`、`docs/getting_started.md`、`pyproject.toml` 與 `requirements-sim.txt` 核對本機一般／模擬環境的 Python、LeRobot、Isaac Sim、Isaac Lab 與 GPU 可用性，把已確認版本和無法執行項目寫入 `docs/entry-level/execution-readiness.md`。
- [x] T002 核對 PR #12、#15、#16、#20、#24 的採用 commit、變更檔案與目前分支差異，在 `docs/entry-level/integration-matrix.md` 列出可獨立整合項、衝突、未採用項及對應回歸指令；保留官方 eval 與原資產，合併操作另依協作規則處理。
- [x] T005 在 `docs/entry-level/validation-matrix.md` 列出各故事的固定初值、命令及必跑場景，明訂診斷資料與正式資料的隔離、官方與自主條件的區分；將重播容差、物理採用、模型、資料量及量測算法列入有負責人和依據的決策表，未決項明列禁止擴大量產的條件。

- [x] T015 [P] [US2] 在 `docs/entry-level/toy-blocks-success.md` 複查 PR #12 的旋轉、邊界、單顆出界與小批保存，執行採用版本的 `tests/test_toy_blocks_success.py` 並與原始 `eval/toy_blocks_collection_eval.py` 比對；若該測試尚不存在先依 T002 記錄整合缺口，禁止宣告通過。
- [x] T016 [P] [US2] 在 `scripts/diagnostics/toy_blocks_control_alignment.py` 建立固定八維命令對照，讀回兩端初始化、第一動作、抓取和 reset 後的有效阻尼／剛性／力矩與速度限制；原版覆寫與共用設定分開記錄，不用模型或 IK 差異代替控制比較。
- [ ] T017 [P] [US2] 在 `scripts/diagnostics/toy_blocks_observation_timing.py` 以移動、停住、閉爪、開爪的固定命令記雙相機更新步號、步進前九維狀態、八維動作和步進後姿態；保留兩端原 reset 行為，換前後回合物件位置查殘影，避免以靜止同圖推定無新幀。保留各相機拍攝步與當下外參，供 #35 投影核對。
- [ ] T018 [P] [US2] 在 `scripts/diagnostics/toy_blocks_reset_contact.py` 固定機座、實體牆與控制設定，只調初始關節角度，重複比較原版／候選的全連桿穿透、接觸、首步角度／速度及穩定性，記錄相同物件條件下雙相機首幀；不得透過移除實體牆作為正式修正。
- [ ] T019 [P] [US2] 在 `scripts/diagnostics/toy_blocks_manipulation_contact.py` 以原版和 PR #15 獨立任務做對照，讀回碰撞幾何、質量、質心、慣性與接觸材質，保存實際指尖抓取、滑落、整臂搬運、釋放和三顆正常入盒後的實際接觸與支撐證據；不把夾具結果外推為整臂成功率。單顆綠塊已完成試跑，三顆正常入盒後的接觸與支撐，以及 PR #44 合併後的整合驗收待做。[試跑報告](toy-blocks-manipulation-contact.md) · [PR #46 已合併，T019 部分交付](https://github.com/WildPig2077/physical-ai26-course-project/pull/46)

- [ ] T020 [US2] 執行 T016–T019，把有效參數、雙視角逐步對照、首次分歧與 reset 差異寫入 `docs/entry-level/engineering-diagnostics.md`，原始證據依 T003 按批次保存，在 `outputs/entry-level/us2/` 彙整摘要與批次索引；將候選物理／姿態是否採用、未決項和正式批次 gate 回填 T005。
- [ ] T021 [US2] 只對 T020 可重現且已定位的差異，在 `packages/simulator/src/simulator/datagen/state_machine/toy_blocks_collection.py`、`packages/simulator/src/simulator/utils/lerobot_recorder.py`、`scripts/rollout.py` 或獨立任務設定實作最小修正；於 `docs/entry-level/engineering-diagnostics.md` 逐項列修改路徑，無需修正者記錄理由，保留官方 eval 和原資產。
- [ ] T022 [US2] 依 T005 重跑受 T021 影響的固定命令、首幀、控制與接觸場景，並執行 `tests/test_episode_buffers.py`、`tests/test_rollout_wiring.py` 及採用 PR 的相關既有檢查，在 `docs/entry-level/engineering-diagnostics.md` 記錄結果；只對已驗證版本放行正式蒐集。

- [x] T039 [P] [US5] 新增 `scripts/analysis/toy_blocks_metrics.py`，以 US1 契約計算 S/(S+F) 並另列官方 S/R、中止與缺失；由 reset 至首次達標算模擬時間；以 `case_id + repeat_id` 和實際條件核對配對，時間／流暢度只比較雙方都成功且有量測者，零分母與不足樣本填 N/A。
- [ ] T040 [US5] 在 `packages/simulator/src/simulator/utils/rollout_log.py` 與 `scripts/rollout.py` 增補相容的資料集外情境鍵、開始／首次達標／結束步及獨立軌跡連結；教師端在 `scripts/datagen/generate.py` 使用同一時鐘語意，保留既有日誌讀取相容性，不把分析真值送入策略。

## B 資料蒐集系統

**WildPig2077 T003–T004、T006–T014**

依已合併的 T004–T006，循錄製、保存、摘要及例外路徑跑通 T007–T014。交付可反查的紀錄及重跑命令。

- [x] T003 於 `docs/entry-level/experiment-log-template.md` 建立本機執行 manifest 範本，記錄 code commit、物理／控制／教師版本、資料與切分版本、模擬 dt、量測頻率、命令與輸出目錄，規定證據置於 `outputs/entry-level/<run_id>/` 且版本不明不得標為正式批次。
- [x] T004 在 `docs/entry-level/attempt-record-contract.md` 定義資料集外的 batch、attempt、trajectory 格式：以 `run_id + round_id + env_id` 唯一識別、以 `case_id + repeat_id` 配對；分列成功／有效失敗／中止／未執行、判成功／寫入／採用、空值與原因，座標用環境局部 m、時間用模擬步號，限制同一寫入索引只對回一次嘗試。
- [x] T006 在 `docs/entry-level/split-contract.md` 定義 case 的三顆實際初始姿態、光照、指令與物理版本，區分訓練／開發／保留用途、逐顆格與聯合排列；規定凍結情境清單及其雜湊，禁止依保留測試結果選模或補採，具體區間與筆數留到 T032 依小批證據決定。

- [x] T007 [US1] 新增 `packages/simulator/src/simulator/utils/attempt_log.py`，依 T004 實作嘗試建立、結束、匯出結果與採用狀態紀錄，保證識別碼唯一、重複結束可辨識、例外留可追查的未完成狀態，且匯入模組不依賴 Isaac Sim。 [PR #44 已合併](https://github.com/WildPig2077/physical-ai26-course-project/pull/44)
- [x] T008 [US1] 在 `scripts/datagen/generate.py` 的 reset／開始／結束／停止生命週期接入 T007，記錄局部 reset XY、批次版本、結束來源與階段；任一環境掉落引起的共用停止須逐環境區分自身失敗和牽連中斷，不推測未發生的結果。 [PR #44 已合併](https://github.com/WildPig2077/physical-ai26-course-project/pull/44)
- [x] T009 [US1] 在 `packages/simulator/src/simulator/utils/lerobot_recorder.py` 接入首筆有效影格位置、有效影格數及匯出事件，記錄略過前五步後的實際起點，保留官方 LeRobot v3 特徵和學生輸入定義。 [PR #44 已合併](https://github.com/WildPig2077/physical-ai26-course-project/pull/44)
- [x] T010 [US1] 在 `packages/simulator/src/simulator/utils/episode_buffers.py` 提供可由 Recorder 取得的實際成功寫入索引／匯出結果，區分無影格、discard、寫入失敗與成功；索引只在實際保存成功後關聯，不以嘗試序號代替資料索引。 [PR #44 已合併](https://github.com/WildPig2077/physical-ai26-course-project/pull/44)
- [x] T011 [US1] 串接 `scripts/datagen/generate.py` 與 `packages/simulator/src/simulator/utils/lerobot_recorder.py` 的最後一輪、手動停止、例外與 finalize 路徑；保留未完成嘗試原因，禁止為補數量而把未完成回合標成功或接到下一次 reset。 [PR #44 已合併](https://github.com/WildPig2077/physical-ai26-course-project/pull/44)
- [x] T012 [US1] 新增 `scripts/analysis/summarize_attempts.py`，依 T004 從紀錄與資料集索引產生嘗試／判成功／寫入／採用四類數量與差額、重複鍵、缺失來源及各環境摘要；發現不一致時輸出可定位的鍵和非零退出碼。 [PR #44 已合併](https://github.com/WildPig2077/physical-ai26-course-project/pull/44)

- [x] T013 [US1] 依 `docs/entry-level/validation-matrix.md` 執行兩環境一成一敗、交換成功者、受牽連中斷、無影格、末輪、停止與寫入失敗驗收，回讀雙視角與首末列，將逐次預期／實際結果寫入 `docs/entry-level/attempt-tracking-validation.md`，原始證據依 T003 按批次保存，在 `outputs/entry-level/us1/` 彙整摘要與批次索引。 [PR #44 已合併](https://github.com/WildPig2077/physical-ai26-course-project/pull/44)
- [x] T014 [US1] 在 `docs/data_collection.md` 補上追蹤開關、實際 CLI、恢復與分析命令、失敗分類和資料索引反查範例，引用 T013 證據並明列已驗證的 Recorder／環境數模式及尚未支援的情況。 [PR #44 已合併](https://github.com/WildPig2077/physical-ai26-course-project/pull/44)

## C 教師最佳化

**WildPig2077 T030–T031**

教師開發可先做。正式比較 T030–T031 等 E 的 T029、T041 都通過，變更控制方式後重驗重播。

- [ ] T030 [US4] 在 `docs/entry-level/teacher-baseline.md` 使用官方 State Machine 起點與凍結開發情境跑小批基準，保存所有嘗試、失敗階段、成敗和軌跡；RMPflow 若參與須獨立記版本及控制模式，不混算資料或以避障到位當入盒成功。
- [ ] T031 [US4] 依 T030 的對準、越盒緣、夾持對象、盒位變化、釋放與等待證據，在 `packages/simulator/src/simulator/datagen/state_machine/toy_blocks_collection.py` 改善一項教師行為；若選用 RMPflow，改於 `scripts/diagnostics/toy_blocks_rmpflow.py` 的隔離入口，並在 `docs/entry-level/teacher-baseline.md` 記錄採用理由及再次八維重播結果。

## D 學生模型開發

**KamiTing T027–T028**

可先準備模型、資料讀取與輸出介面。T026 通過後才用小樣本執行 T027–T028，結果交 E 的 T029。交樣本時不用等試訓完成。

- [ ] T027 [US3] 在 `docs/entry-level/il-smoke-run.md` 依 `docs/lerobot_training.md` 選一個現有雙相機、九維狀態、八維動作相容的 IL 模型，列出小樣本、seed、短步數、本機輸出及不推送設定並執行短訓練；保留實際設定與退出結果，模型只是流程試跑選擇。
- [ ] T028 [US3] 依 `docs/rollout.md` 用 T027 checkpoint 執行 `scripts/rollout.py`，核對 processor、輸入維度、八維輸出及 episode 結束，將命令、成敗、缺檔和異常寫入 `docs/entry-level/il-smoke-run.md`，停用外部真值讀取，不改官方公開評測。

## E 小批資料交接

**KamiTing T024、T026、T029、T041 · WildPig2077 T023、T025**

T022、T040 通過後交 T023。T024、T025、T041 並行，T026 先定容差再判讀。重播通過後接 D 的試訓，T029 和 T041 共同決定能否進入正式比較。

- [ ] T023 [US3] 在 `docs/entry-level/handoff-manifest.md` 登記一段成功示範、一筆失敗嘗試、兩者初始姿態／光照／文字、控制／物理／教師版本、資料索引及本機路徑，標記只供流程試跑，連到 US1 的唯一嘗試鍵。附 #35 已啟用的真值索引或缺值原因。
- [ ] T024 [P] [US3] 新增 `scripts/analysis/validate_handoff.py`，按 T023 清單讀回 LeRobot v3 雙影像、九維實測狀態、八維動作、文字、物件欄位與首末影格；檢查維度、有限值、索引／來源與時間對應，分開驗證 #35 影格與事件對應。拒絕將真值、教師額外速度或未來影格當學生輸入或八維動作。
- [ ] T025 [P] [US3] 新增 `scripts/diagnostics/toy_blocks_replay.py`，恢復 T023 的初值，分別標出 reset 與首筆狀態，以實際回讀的七軸絕對角度加夾爪重播；沿用 Rollout 的八維展開與控制邏輯，不暗中補送教師額外速度目標。
- [ ] T026 [US3] 在 `docs/entry-level/replay-acceptance.md` 先依 US2 量測選定軌跡、末端、夾爪與物件偏差的容差和比對區間，再用 T024 回讀與 T025 重播的證據比較原教師與八維重播的抓取／釋放／入盒，RMPflow 額外速度依賴者只列診斷，未通過不得採用。

- [ ] T029 [US3] 在 `docs/entry-level/handoff-manifest.md` 彙整 T024–T028 的回讀／重播／短訓練／載入結果與雙方交接判定，依 `outputs/entry-level/us3/` 的批次索引引用各批原始證據；未通過時列可重現原因及回到 US2 或教師修正的入口。
- [ ] T041 [US5] 在 `docs/entry-level/metrics-validation.md` 先用靜止、等速、急停及不足樣本核對 RMS Jerk 候選，決定並凍結七軸實測速度的取樣、濾波、二階差分和起訖；以成功／逾時／牽連中止三筆驗證分母與計時，透過 T039 重算並檢查未接入下一回合 reset。

## F 正式資料蒐集

**WildPig2077 T032–T036**

C 與 E 通過後執行。T035 前雙方確認取樣、預算與 #35 要保留的欄位。T036 前由 KamiTing 確認可讀回，不用保留集選擇補採策略。

- [ ] T032 [US4] 在 `docs/entry-level/position-protocol.md` 依小批可達性、視野、物件間距、抓放與成功篩選結果，決定三顆及盒位訓練／驗證區、配對容差、網格、每格最低筆數、正式資料量與評測回合；按 T006 凍結 train/dev/holdout 清單及雜湊，未有足夠依據則明列停止量產。
- [ ] T033 [US4] 新增 `scripts/datagen/toy_blocks_sampling.py`，依 T032 分組設定三顆相對錄製中心的 pose_ranges 及收納盒起點，記錄目標、重抽、實際初值、間距及盒緣干涉；在 `scripts/datagen/generate.py` 加入明確選用入口，不因重抽達上限便把重疊案例當可操作成功。
- [ ] T034 [US4] 新增 `scripts/analysis/toy_blocks_coverage.py`，以 LeRobot 首筆及對時盒位產生逐顆格、盒格、三顆排列、四件組合、相對位置、區外及洩漏摘要，依 US1 分列嘗試／成功／寫入／採用；於 `docs/entry-level/position-protocol.md` 記錄現有 `ingest → verify → compare` 命令及配套規格位置。
- [ ] T035 [US4] 依 T032 規格與預算、雙方確認的 #35 欄位分批蒐集正式資料，按教師／物理／控制版本分開保存，執行 T012、T024、T025、T034，將批次索引與未達格寫入 `docs/entry-level/dataset-release.md`，實際資料留在 `datasets/`，不得把失敗嘗試混入成功訓練示範。
- [ ] T036 [US4] 在 `docs/entry-level/dataset-release.md` 交付教師基準／改進結果、版本、命令、資料與切分清單、覆蓋圖、缺額、失敗摘要和重播證據；確認 #23 可讀回後連同已採用的真值索引凍結版本，擴區與等量補採另列選做，不更動已凍結保留集。

## G 學生訓練與最佳化

**KamiTing T037–T038**

T036 後才正式訓練。#23 的 S0 是 ACT 參考，S1 是輕量模型，S2–S4 依證據選做定位、抓取意圖與平滑實驗。S0 與 S1 是整體架構比較，另保留一項受控改進。

- [ ] T037 [US5] 在 `docs/entry-level/il-experiment-protocol.md` 依 US3 相容性與本機資源選定正式基準模型，凍結資料／切分版本、預算、seed 組與選模規則；以官方觀測和八維動作為基準。依開發集選一項改動，可選 #35 已驗收的訓練標籤作輔助監督。鎖定容許取捨，不用保留測試選值。
- [ ] T038 [US5] [盒位資料對照](experiment-protocol.md#收納盒資料對照)固定架構及合格示範數，與模型比較分列。按 T037 執行基準與單項改進訓練，將實際命令、超參數、曲線、訓練步數、時間、checkpoint 路徑與中止記錄寫入 `docs/entry-level/il-training-results.md`，權重留在 `outputs/train/`；資源不足先降低已記錄的試跑規模或明列未執行，不自行開雲端。若採輔助監督，記錄來源、損失、權重與有效比例，停用外部標籤後驗證自主執行。

<a id="phase-8polish-與跨故事交付"></a>

## H 正式評測與交付

**KamiTing T042–T043、T045 · WildPig2077 T044、T046**

T038 定版後做 T042–T043。只在雙方皆成功且量測完整的配對比較時間及流暢度。T044、T045 可並行，最後以 T046 彙整。

- [ ] T042 [US5] 分列固定盒位、未見盒位、聯合排列及途中適應。模型定版後依 `docs/entry-level/il-experiment-protocol.md` 執行原始 `eval/toy_blocks_collection_eval.py` 與獨立保留情境 rollout，以相同 case/repeat 實際條件取得教師對照，依 T003 按批次保存原始日誌、軌跡和失敗片段，在 `outputs/entry-level/us5/` 彙整摘要與批次索引，不改官方判定或用保留結果重選模型。
- [ ] T043 [US5] 在 `docs/entry-level/il-evaluation-results.md` 用 T039 彙整覆蓋內外、保留類別、教師／學生四種成敗組合、成功率、成功時間中位數、雙方成功配對差值與數量、流暢度、缺測／不配對原因及成本；未做控制實驗不得把學生改善歸因於教師改善。

- [ ] T044 在 `docs/entry-level/end-to-end-validation.md` 整理可從乾淨環境重跑 US1→US5 的前置條件、實際命令、資料／checkpoint 本機位置及期望輸出，重跑最小追蹤與小樣本交接，明列無法在本機重現的正式實驗，不內嵌完整實作程式。
- [ ] T045 依 `docs/entry-level/integration-matrix.md` 執行採用變更對應的既有回歸檢查及文件連結／空白檢查，對照原始官方 eval、資產與版本清單，將失敗、基準可重現問題和未驗證項寫入 `docs/entry-level/execution-readiness.md`。
- [ ] T046 在 `docs/entry-level/progress/physical-ai-execution-plan.md` 回填 M0–M5 已完成證據、仍未決參數、失敗結果與下一輪假設，連到各故事交付並整理可供後續 PR 審閱的變更摘要；保留既有文件、排除資料與權重，不主動發布 PR 或遠端留言。

## 共同驗收

- 共用規格確認後，T007–T014 與 T039 可並行。追蹤驗收只證明嘗試能對回資料，正式採用仍要驗證物理、控制與重播。
- T023 交付後可並行做 T024、T025、T041。T026 發現八維重播不符時，回查起點、控制和教師依賴，暫停採用該批。
- 正式評測只使用已定版模型。失敗、未執行、無法重現及缺測都要註明原因。每次執行保留版本、命令、證據與限制。

## 選做實驗與既有任務的對應

[Issue #38](https://github.com/WildPig2077/physical-ai26-course-project/issues/38) 探索物理軌跡與視覺渲染解耦。以下僅補充試行時的交接內容，沿用原有分工、依賴及進度。未採用時照常使用同步錄製，不增加 IL 基準的前置條件。

| 既有任務 | 原任務主責 | 選做時補充的證據與核對分工 |
|---|---|---|
| T009 | WildPig2077 | 保存[原始物理軌跡](ground-truth-collection.md#6-物理軌跡與視覺渲染解耦)，建立與嘗試鍵的索引，包含首筆錄製前的狀態 |
| T017 | KamiTing | 比對同步與離線的拍攝步、兩台相機外參、重複影格和動作時序 |
| T023 | WildPig2077 | 隨小批交付可還原的軌跡樣本、版本、重建指令與對照影格 |
| T024 | KamiTing | 從衍生資料集回查[原始軌跡、來源步及切分](attempt-record-contract.md#原始軌跡與衍生資料版本關係)，驗證學生端回讀 |
| T025 | WildPig2077 | WildPig2077 交付八維動作重播證據。KamiTing 分開核對場景還原與動作重播結果，維持原重播判準 |
| T035 | WildPig2077 | 依[小批驗收](validation-matrix.md#9-離線場景還原與視覺資料生成驗收)與雙方確認結果選擇同步或離線生成 |
| T036 | WildPig2077 | 採用離線方案時一併凍結來源軌跡、渲染設定、衍生資料版本、索引及切分 |
