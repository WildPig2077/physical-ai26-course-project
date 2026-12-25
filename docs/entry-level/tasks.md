# Tasks：純 IL 積木入盒、示範交接與位置泛化

**輸入**：[physical-ai-execution-plan.md](physical-ai-execution-plan.md)，2026-12-22。
**執行順序**見[雙人有向進度圖](physical-ai-execution-plan.md#分工總覽與平行依賴圖)。下方依主題保留原編號，T039–T041 提前執行。
**勾選依據**：依[執行規劃圖](physical-ai-execution-plan.html)已核對的 PR 交付及驗收證據勾選。

## 來源、規則與路徑

依使用者指定的執行規劃產生。尚無正式 `spec.md`、`plan.md`、`research.md`、`data-model.md`、`contracts/`、`quickstart.md`；US1–US5 及優先序為本次由 M0–M5 整理，並非既有 spec 的故事編號。`setup-tasks.sh --json` 使用不持久化的目錄覆寫指向 `docs/`，因無 `plan.md` 退出；本文件直接採用父目錄 `.specify/templates/tasks-template.md` 的階段結構。未偽造 setup JSON 或變更 Spec Kit 設定。

constitution 仍為範本，協作以 repo 的 `AGENTS.md` 為準。正式 Spec Kit 規格與治理補齊後須再核對本清單；不宣稱前次 speckit-plan 已完成。前後 hooks 均檢查父目錄與 repo 的 `.specify/extensions.yml`，不存在則無 hook 可執行。

所有路徑相對 repo 根目錄；下列尚不存在的檔案是預定新增位置。`docs/entry-level/` 下已存在同名文件應增補，避免覆蓋組員內容。`outputs/entry-level/` 是本機證據目錄，資料、影片、權重及大型軌跡不提交。PR #12／#15／#16／#20／#24 仍需依實際採用版本整合，不假設分支已有其功能，也不自動合併或發 PR。

標記 `[P]` 表示同一批、前置任務完成後可平行處理不同檔案；本清單不會自行啟動其他代理。未要求 TDD，不新增專門的單元測試撰寫任務；仍保留原規劃明訂的行為驗收、實驗及既有回歸檢查。

## Phase 1：Setup

**目的**：確認本機環境、版本與證據保存方式，不啟動正式訓練或雲端資源。

- [x] T001 依 `AGENTS.md`、`docs/getting_started.md`、`pyproject.toml` 與 `requirements-sim.txt` 核對本機一般／模擬環境的 Python、LeRobot、Isaac Sim、Isaac Lab 與 GPU 可用性，把已確認版本和無法執行項目寫入 `docs/entry-level/execution-readiness.md`。
- [x] T002 核對 PR #12、#15、#16、#20、#24 的採用 commit、變更檔案與目前分支差異，在 `docs/entry-level/integration-matrix.md` 列出可獨立整合項、衝突、未採用項及對應回歸指令；保留官方 eval 與原資產，合併操作另依協作規則處理。
- [x] T003 於 `docs/entry-level/experiment-log-template.md` 建立本機執行 manifest 範本，記錄 code commit、物理／控制／教師版本、資料與切分版本、模擬 dt、量測頻率、命令與輸出目錄，規定證據置於 `outputs/entry-level/<run_id>/` 且版本不明不得標為正式批次。

## Phase 2：Foundational

**兩人並行定義共用規則。** T001、T002 完成後即可開始 T005，無須等 T003。T003 完成後可開始 T004、T006。雙方共同確認 T004–T006 後才進入故事實作，先並行處理 T007–T014 與 T039。

- [x] T004 在 `docs/entry-level/attempt-record-contract.md` 定義資料集外的 batch、attempt、trajectory 格式：以 `run_id + round_id + env_id` 唯一識別、以 `case_id + repeat_id` 配對；分列成功／有效失敗／中止／未執行、判成功／寫入／採用、空值與原因，座標用環境局部 m、時間用模擬步號，限制同一寫入索引只對回一次嘗試。
- [x] T005 在 `docs/entry-level/validation-matrix.md` 列出各故事的固定初值、命令及必跑場景，明訂診斷資料與正式資料的隔離、官方與自主條件的區分；將重播容差、物理採用、模型、資料量及量測算法列入有負責人和依據的決策表，未決項明列禁止擴大量產的條件。
- [ ] T006 在 `docs/entry-level/split-contract.md` 定義 case 的三顆實際初始姿態、光照、指令與物理版本，區分訓練／開發／保留用途、逐顆格與聯合排列；規定凍結情境清單及其雜湊，禁止依保留測試結果選模或補採，具體區間與筆數留到 T032 依小批證據決定。

## Phase 3：US1 — 每次示範嘗試可追溯（P1，MVP）

**使用者故事**：資料蒐集者能區分沒抽到、操作失敗、受牽連中斷、漏存與品質排除，並從每筆資料唯一追到原始嘗試。對應 #18、M1。

**獨立驗收**：不需訓練模型；兩環境一成一敗並交換成功者、單環境掉落、零影格、末輪與停止情境均能對回嘗試；四種數量的差額有解釋，沒有重複、跨環境串接或未說明的遺失。

- [ ] T007 [US1] 新增 `packages/simulator/src/simulator/utils/attempt_log.py`，依 T004 實作嘗試建立、結束、匯出結果與採用狀態紀錄，保證識別碼唯一、重複結束可辨識、例外留可追查的未完成狀態，且匯入模組不依賴 Isaac Sim。
- [ ] T008 [US1] 在 `scripts/datagen/generate.py` 的 reset／開始／結束／停止生命週期接入 T007，記錄局部 reset XY、批次版本、結束來源與階段；任一環境掉落引起的共用停止須逐環境區分自身失敗和牽連中斷，不推測未發生的結果。
- [ ] T009 [US1] 在 `packages/simulator/src/simulator/utils/lerobot_recorder.py` 接入首筆有效影格位置、有效影格數及匯出事件，記錄略過前五步後的實際起點，保留官方 LeRobot v3 特徵和學生輸入定義。
- [ ] T010 [US1] 在 `packages/simulator/src/simulator/utils/episode_buffers.py` 提供可由 Recorder 取得的實際成功寫入索引／匯出結果，區分無影格、discard、寫入失敗與成功；索引只在實際保存成功後關聯，不以嘗試序號代替資料索引。
- [ ] T011 [US1] 串接 `scripts/datagen/generate.py` 與 `packages/simulator/src/simulator/utils/lerobot_recorder.py` 的最後一輪、手動停止、例外與 finalize 路徑；保留未完成嘗試原因，禁止為補數量而把未完成回合標成功或接到下一次 reset。
- [ ] T012 [US1] 新增 `scripts/analysis/summarize_attempts.py`，依 T004 從紀錄與資料集索引產生嘗試／判成功／寫入／採用四類數量與差額、重複鍵、缺失來源及各環境摘要；發現不一致時輸出可定位的鍵和非零退出碼。
- [ ] T013 [US1] 依 `docs/entry-level/validation-matrix.md` 執行兩環境一成一敗、交換成功者、受牽連中斷、無影格、末輪、停止與寫入失敗驗收，回讀雙視角與首末列，將逐次預期／實際結果寫入 `docs/entry-level/attempt-tracking-validation.md`，原始證據依 T003 按批次保存，在 `outputs/entry-level/us1/` 彙整摘要與批次索引。
- [ ] T014 [US1] 在 `docs/data_collection.md` 補上追蹤開關、實際 CLI、恢復與分析命令、失敗分類和資料索引反查範例，引用 T013 證據並明列已驗證的 Recorder／環境數模式及尚未支援的情況。

**Checkpoint**：T001–T014 為 MVP；僅證明追蹤閉環，不代表物理、教師或正式資料已驗收。

## Phase 4：US2 — 能定位工程差異並決定正式環境（P1）

**使用者故事**：工程負責人可在相同初值與命令下辨識成功判定、控制、影像時序、碰撞和 reset 的差異。對應 #2、#3、#6、#17、#19、M1。

**依賴**：US1；診斷入口只讀共用記錄契約，不互相修改 State Machine 或官方 eval。

**獨立驗收**：固定命令即可完成，不需學生模型；成功判定旋轉與邊界、有效阻尼、雙相機逐步表、原版／候選 reset 及整臂接觸均有版本化證據。無法驗收時明列阻擋正式資料的項目。

- [ ] T015 [P] [US2] 在 `docs/entry-level/toy-blocks-success.md` 複查 PR #12 的旋轉、邊界、單顆出界與小批保存，執行採用版本的 `tests/test_toy_blocks_success.py` 並與原始 `eval/toy_blocks_collection_eval.py` 比對；若該測試尚不存在先依 T002 記錄整合缺口，禁止宣告通過。
- [ ] T016 [P] [US2] 在 `scripts/diagnostics/toy_blocks_control_alignment.py` 建立固定八維命令對照，讀回兩端初始化、第一動作、抓取和 reset 後的有效阻尼／剛性／力矩與速度限制；原版覆寫與共用設定分開記錄，不用模型或 IK 差異代替控制比較。
- [ ] T017 [P] [US2] 在 `scripts/diagnostics/toy_blocks_observation_timing.py` 以移動、停住、閉爪、開爪的固定命令記雙相機更新步號、步進前九維狀態、八維動作和步進後姿態；保留兩端原 reset 行為，換前後回合物件位置查殘影，避免以靜止同圖推定無新幀。保留各相機拍攝步與當下外參，供 #35 投影核對。
- [ ] T018 [P] [US2] 在 `scripts/diagnostics/toy_blocks_reset_contact.py` 固定機座、實體牆與控制設定，只調初始關節角度，重複比較原版／候選的全連桿穿透、接觸、首步角度／速度及穩定性，記錄相同物件條件下雙相機首幀；不得透過移除實體牆作為正式修正。
- [ ] T019 [P] [US2] 在 `scripts/diagnostics/toy_blocks_manipulation_contact.py` 以原版和 PR #15 獨立任務做對照，讀回碰撞幾何、質量、質心、慣性與接觸材質，保存實際指尖抓取、滑落、整臂搬運、釋放和盒內堆疊證據；不把夾具結果外推為整臂成功率。
- [ ] T020 [US2] 執行 T016–T019，把有效參數、雙視角逐步對照、首次分歧與 reset 差異寫入 `docs/entry-level/engineering-diagnostics.md`，原始證據依 T003 按批次保存，在 `outputs/entry-level/us2/` 彙整摘要與批次索引；將候選物理／姿態是否採用、未決項和正式批次 gate 回填 T005。
- [ ] T021 [US2] 只對 T020 可重現且已定位的差異，在 `packages/simulator/src/simulator/datagen/state_machine/toy_blocks_collection.py`、`packages/simulator/src/simulator/utils/lerobot_recorder.py`、`scripts/rollout.py` 或獨立任務設定實作最小修正；於 `docs/entry-level/engineering-diagnostics.md` 逐項列修改路徑，無需修正者記錄理由，保留官方 eval 和原資產。
- [ ] T022 [US2] 依 T005 重跑受 T021 影響的固定命令、首幀、控制與接觸場景，並執行 `tests/test_episode_buffers.py`、`tests/test_rollout_wiring.py` 及採用 PR 的相關既有檢查，在 `docs/entry-level/engineering-diagnostics.md` 記錄結果；只對已驗證版本放行正式蒐集。

## Phase 5：US3 — 教師資料能以官方八維介面交接（P2）

**使用者故事**：#23 可取得 #4 的小樣本與初值，回讀、重播並跑通短訓練和 checkpoint rollout。對應 #4、#23、M2。[#35 真值規格](ground-truth-collection.md)另驗影格與事件對應。

**依賴**：T022 工程驗收通過且 T040 日誌接通。此階段可用隔離的小樣本，不要求 US4 的正式資料；未完成物理驗收前不得擴大訓練。

**獨立驗收**：一段成功示範、一筆失敗紀錄及初始條件可唯一追溯；原教師與八維回讀軌跡在事先選定容差下可比較；短訓練 checkpoint 能載入並輸出八維動作，不以此聲稱已學會任務。

- [ ] T023 [US3] 在 `docs/entry-level/handoff-manifest.md` 登記一段成功示範、一筆失敗嘗試、兩者初始姿態／光照／文字、控制／物理／教師版本、資料索引及本機路徑，標記只供流程試跑，連到 US1 的唯一嘗試鍵。附 #35 已啟用的真值索引或缺值原因。
- [ ] T024 [P] [US3] 新增 `scripts/analysis/validate_handoff.py`，按 T023 清單讀回 LeRobot v3 雙影像、九維實測狀態、八維動作、文字、物件欄位與首末影格；檢查維度、有限值、索引／來源與時間對應，分開驗證 #35 影格與事件對應。拒絕將真值、教師額外速度或未來影格當學生輸入或八維動作。
- [ ] T025 [P] [US3] 新增 `scripts/diagnostics/toy_blocks_replay.py`，恢復 T023 的初值，分別標出 reset 與首筆狀態，以實際回讀的七軸絕對角度加夾爪重播；沿用 Rollout 的八維展開與控制邏輯，不暗中補送教師額外速度目標。
- [ ] T026 [US3] 在 `docs/entry-level/replay-acceptance.md` 先依 US2 量測選定軌跡、末端、夾爪與物件偏差的容差和比對區間，再用 T024 回讀與 T025 重播的證據比較原教師與八維重播的抓取／釋放／入盒，RMPflow 額外速度依賴者只列診斷，未通過不得採用。
- [ ] T027 [US3] 在 `docs/entry-level/il-smoke-run.md` 依 `docs/lerobot_training.md` 選一個現有雙相機、九維狀態、八維動作相容的 IL 模型，列出小樣本、seed、短步數、本機輸出及不推送設定並執行短訓練；保留實際設定與退出結果，模型只是流程試跑選擇。
- [ ] T028 [US3] 依 `docs/rollout.md` 用 T027 checkpoint 執行 `scripts/rollout.py`，核對 processor、輸入維度、八維輸出及 episode 結束，將命令、成敗、缺檔和異常寫入 `docs/entry-level/il-smoke-run.md`，停用外部真值讀取，不改官方公開評測。
- [ ] T029 [US3] 在 `docs/entry-level/handoff-manifest.md` 彙整 T024–T028 的回讀／重播／短訓練／載入結果與雙方交接判定，依 `outputs/entry-level/us3/` 的批次索引引用各批原始證據；未通過時列可重現原因及回到 US2 或教師修正的入口。

## Phase 6：US4 — 教師改進與正式資料可驗收（P2）

**使用者故事**：#4 能提供可重現教師、明確位置分布、可信切分及可讀回的正式示範。對應 #4、#5、M3。

**依賴**：T029 交接驗收與 T041 量測驗證都通過後才開始 T030。正式物理／控制版本明確，重播相容性已驗收。

**獨立驗收**：不需學生最終成績；教師基準／改進用相同開發案例，全嘗試可追查，位置覆蓋含聯合排列，保留集無洩漏，正式批次通過八維回讀重播。

- [ ] T030 [US4] 在 `docs/entry-level/teacher-baseline.md` 使用官方 State Machine 起點與凍結開發情境跑小批基準，保存所有嘗試、失敗階段、成敗和軌跡；RMPflow 若參與須獨立記版本及控制模式，不混算資料或以避障到位當入盒成功。
- [ ] T031 [US4] 依 T030 的對準、越盒緣、釋放與等待證據，在 `packages/simulator/src/simulator/datagen/state_machine/toy_blocks_collection.py` 改善一項教師行為；若選用 RMPflow，改於 `scripts/diagnostics/toy_blocks_rmpflow.py` 的隔離入口，並在 `docs/entry-level/teacher-baseline.md` 記錄採用理由及再次八維重播結果。
- [ ] T032 [US4] 在 `docs/entry-level/position-protocol.md` 依小批可達性、視野、物件間距、抓放與成功篩選結果，決定三顆訓練／驗證區、網格、每格最低筆數、正式資料量與評測回合；按 T006 凍結 train/dev/holdout 清單及雜湊，未有足夠依據則明列停止量產。
- [ ] T033 [US4] 新增 `scripts/datagen/toy_blocks_sampling.py`，將 T032 的隔離取樣規格轉成各顆相對錄製中心的 pose_ranges，記錄目標、重抽、實際初值和間距；在 `scripts/datagen/generate.py` 加入明確選用入口，不因重抽達上限便把重疊案例當可操作成功。
- [ ] T034 [US4] 新增 `scripts/analysis/toy_blocks_coverage.py`，依 T032 與實際 LeRobot 首筆欄位產生逐顆格、三顆聯合排列、區外及保留洩漏摘要，並按 US1 嘗試／成功／採用分布分列；於 `docs/entry-level/position-protocol.md` 記錄現有 `ingest → verify → compare` 命令及配套規格位置。
- [ ] T035 [US4] 依 T032 規格與預算、雙方確認的 #35 欄位分批蒐集正式資料，按教師／物理／控制版本分開保存，執行 T012、T024、T025、T034，將批次索引與未達格寫入 `docs/entry-level/dataset-release.md`，實際資料留在 `datasets/`，不得把失敗嘗試混入成功訓練示範。
- [ ] T036 [US4] 在 `docs/entry-level/dataset-release.md` 交付教師基準／改進結果、版本、命令、資料與切分清單、覆蓋圖、缺額、失敗摘要和重播證據；確認 #23 可讀回後連同已採用的真值索引凍結版本，擴區與等量補採另列選做，不更動已凍結保留集。

## Phase 7：US5 — 固定資料比較 IL 並完成配對評測（P3）

**使用者故事**：#23 能分辨學生改進與教師差距，且結果可在相同情境重跑。對應 #23、#5、M4–M5。

**依賴**：T039 在 T004–T006 確認後試算。T014、T039 完成後接上 T040，T023 後做 T041。T037–T038 等 T036 正式資料定版，T042–T043 等模型定版。

**獨立驗收**：固定正式資料和預算，基準／單項改進各有設定、曲線、checkpoint 與自主 rollout；原始公開評測及保留情境分報，成敗分母、配對、缺測和未改善案例可由原始紀錄重算。

- [ ] T037 [US5] 在 `docs/entry-level/il-experiment-protocol.md` 依 US3 相容性與本機資源選定正式基準模型，凍結資料／切分版本、預算、seed 組與選模規則；以官方觀測和八維動作為基準。依開發集選一項改動，可選 #35 已驗收的訓練標籤作輔助監督。鎖定容許取捨，不用保留測試選值。
- [ ] T038 [US5] 按 T037 執行基準與單項改進訓練，將實際命令、超參數、曲線、訓練步數、時間、checkpoint 路徑與中止記錄寫入 `docs/entry-level/il-training-results.md`，權重留在 `outputs/train/`；資源不足先降低已記錄的試跑規模或明列未執行，不自行開雲端。若採輔助監督，記錄來源、損失、權重與有效比例，停用外部標籤後驗證自主執行。
- [ ] T039 [P] [US5] 新增 `scripts/analysis/toy_blocks_metrics.py`，以 US1 契約計算 S/(S+F) 並另列官方 S/R、中止與缺失；由 reset 至首次達標算模擬時間；以 `case_id + repeat_id` 和實際條件核對配對，時間／流暢度只比較雙方都成功且有量測者，零分母與不足樣本填 N/A。
- [ ] T040 [US5] 在 `packages/simulator/src/simulator/utils/rollout_log.py` 與 `scripts/rollout.py` 增補相容的資料集外情境鍵、開始／首次達標／結束步及獨立軌跡連結；教師端在 `scripts/datagen/generate.py` 使用同一時鐘語意，保留既有日誌讀取相容性，不把分析真值送入策略。
- [ ] T041 [US5] 在 `docs/entry-level/metrics-validation.md` 先用靜止、等速、急停及不足樣本核對 RMS Jerk 候選，決定並凍結七軸實測速度的取樣、濾波、二階差分和起訖；以成功／逾時／牽連中止三筆驗證分母與計時，透過 T039 重算並檢查未接入下一回合 reset。
- [ ] T042 [US5] 模型定版後依 `docs/entry-level/il-experiment-protocol.md` 執行原始 `eval/toy_blocks_collection_eval.py` 與獨立保留情境 rollout，以相同 case/repeat 實際條件取得教師對照，依 T003 按批次保存原始日誌、軌跡和失敗片段，在 `outputs/entry-level/us5/` 彙整摘要與批次索引，不改官方判定或用保留結果重選模型。
- [ ] T043 [US5] 在 `docs/entry-level/il-evaluation-results.md` 用 T039 彙整覆蓋內外、保留類別、教師／學生四種成敗組合、成功率、成功時間中位數、雙方成功配對差值與數量、流暢度、缺測／不配對原因及成本；未做控制實驗不得把學生改善歸因於教師改善。

## Phase 8：Polish 與跨故事交付

- [ ] T044 在 `docs/entry-level/end-to-end-validation.md` 整理可從乾淨環境重跑 US1→US5 的前置條件、實際命令、資料／checkpoint 本機位置及期望輸出，重跑最小追蹤與小樣本交接，明列無法在本機重現的正式實驗，不內嵌完整實作程式。
- [ ] T045 依 `docs/entry-level/integration-matrix.md` 執行採用變更對應的既有回歸檢查及文件連結／空白檢查，對照原始官方 eval、資產與版本清單，將失敗、基準可重現問題和未驗證項寫入 `docs/entry-level/execution-readiness.md`。
- [ ] T046 在 `docs/entry-level/physical-ai-execution-plan.md` 回填 M0–M5 已完成證據、仍未決參數、失敗結果與下一輪假設，連到各故事交付並整理可供後續 PR 審閱的變更摘要；保留既有文件、排除資料與權重，不主動發布 PR 或遠端留言。

## 依賴與執行順序

完整分工見[雙人有向進度圖](physical-ai-execution-plan.md#分工總覽與平行依賴圖)。各組內依編號執行，平行入口和提前量測依下列條件安排。

- **共用規則確認後**，WildPig2077 做 T007–T014，KamiTing 用合成紀錄試算 T039。此時只驗算指標，不產生成績。
- **交樣本前**，T014 和 T039 都完成後接上 T040，統一示範與 Rollout 的計時和軌跡。T022 與 T040 都完成後，WildPig2077 再交 T023 的成功示範和失敗紀錄。
- **比較教師前**，T023 後可分開做 T024、T025 及 T041。T029 確認示範能重播、短訓練和載入，T041 確認成功率分母、完成時間及流暢度算法。兩者都通過才做 T030，讓基準與改進版使用同一套量測。
- **正式訓練前**，等 T036 凍結資料與切分。T038 模型定版後才跑 T042–T043，另列官方與保留情境結果。

## 每個故事的平行執行例

| 故事 | 前置完成後的安排 | 檔案衝突與整合點 |
| --- | --- | --- |
| US1 | T007–T012 依序實作；T013 多種場景可分批收集。 | generate／Recorder／buffer 生命週期相依，不標虛假的平行實作。 |
| US2 | T015、T016、T017、T018、T019 可各自處理不同報告或診斷入口。 | T020 集中寫共用報告；共用程式修正在 T021 串行整合。 |
| US3 | T023 後平行做 T024 回讀檢查、T025 重播入口。 | T026 整合兩者，之後才短訓練及載入。 |
| US4 | T030–T036 依證據與凍結版本順序；單一教師版本下可分批蒐集。 | 不在 teacher／sampling／manifest 尚變動時平行量產。 |
| US5 | T039 與 T007–T014 平行，T041 與 T024、T025 平行。 | T040 修改錄製程式時先與組員排定時段，避免與 T021 同改。T042 沿用已驗收的量測。 |

## 實作策略與完成統計

1. 先交付 **T001–T014，追蹤 MVP**，同步試算 T039：無需大批資料或模型即可驗證一次嘗試到寫入索引的閉環。
2. 完成 US2 與 T040，再交付 US3 小樣本端到端流程和 T041 量測驗證；此時才能判斷資料是否可學、正式環境是否可用。
3. US4 凍結教師與資料後，US5 固定資料比較一項 IL 改進，最後執行公開與保留評測。
4. 開發時先執行決策和診斷任務；若必要門檻無法依證據決定，保留診斷結果並停止其下游正式執行，不捏造數值。

共 **46 項**：Setup 3、Foundation 3、US1 8、US2 8、US3 7、US4 7、US5 7、Polish 3。共 8 項 `[P]` 任務（T015–T019、T024–T025、T039），是否同時啟動仍受表內前置條件與硬體資源限制。所有任務均含 checkbox、連續 ID、故事階段標籤及明確檔案路徑。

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
