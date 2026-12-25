# WildPig2077 個人任務清單

主責：教師、錄製追蹤與資料交付。

目標：從可追查的示範嘗試，到能被學生端讀回與重播的正式資料。

共 23 項主責任務，皆尚未執行；此清單為本次分工建議。完整要求沿用 [tasks.md](tasks.md)，分工總覽見 [執行規劃](physical-ai-execution-plan.md)／[依賴圖](physical-ai-execution-plan.html)。

## 01 / 我的執行順序與平行窗口

- **先建立批次範本。** 完成 T003 後接著做 T004、T006。KamiTing 可同時從 T001、T002 接續做 T005，之後再一起複核。
- **工程階段：** 依序完成 T007–T014，讓 KamiTing 用同一份規格試算 T039。T014 後約好 T040 的錄製程式修改時段，做 T019，與 T015–T018 平行。
- **交接階段：** T022 和 T040 完成後交 T023，附一成一敗的紀錄與初值。做 T025 八維重播，與 KamiTing 的 T024 回讀和 T041 量測驗證平行。
- **資料階段：** 拿到 T029 和 T041 的驗收結果後做 T030–T036。交付正式資料後提供配對教師軌跡，T043 後做 T044，收齊 T045 再做 T046。

## 02 / 我的逐項任務

每項保留原始任務要求與路徑；依階段前置條件執行。

### 環境與版本準備

前置與順序：現在可整理；T001–T002 與 T003 可由兩人平行進行。

- [ ] **T003** 於 `docs/entry-level/experiment-log-template.md` 建立本機執行 manifest 範本，記錄 code commit、物理／控制／教師版本、資料與切分版本、模擬 dt、量測頻率、命令與輸出目錄，規定證據置於 `outputs/entry-level/<run_id>/` 且版本不明不得標為正式批次。

### 共用紀錄、驗收與切分

T004、T006 以 T003 的批次範本為依據。雙方共同確認 T004–T006 後，才開始 T007–T014 與 T039。

- [ ] **T004** 在 `docs/entry-level/attempt-record-contract.md` 定義資料集外的 batch、attempt、trajectory 格式：以 `run_id + round_id + env_id` 唯一識別、以 `case_id + repeat_id` 配對；分列成功／有效失敗／中止／未執行、判成功／寫入／採用、空值與原因，座標用環境局部 m、時間用模擬步號，限制同一寫入索引只對回一次嘗試。
- [ ] **T006** 在 `docs/entry-level/split-contract.md` 定義 case 的三顆實際初始姿態、光照、指令與物理版本，區分訓練／開發／保留用途、逐顆格與聯合排列；規定凍結情境清單及其雜湊，禁止依保留測試結果選模或補採，具體區間與筆數留到 T032 依小批證據決定。

### US1：追蹤 MVP

前置與順序：Foundation 通過後，T007–T014 依序實作與驗收；錄製生命週期由同一位主責整合。

- [ ] **T007** [US1] 新增 `packages/simulator/src/simulator/utils/attempt_log.py`，依 T004 實作嘗試建立、結束、匯出結果與採用狀態紀錄，保證識別碼唯一、重複結束可辨識、例外留可追查的未完成狀態，且匯入模組不依賴 Isaac Sim。
- [ ] **T008** [US1] 在 `scripts/datagen/generate.py` 的 reset／開始／結束／停止生命週期接入 T007，記錄局部 reset XY、批次版本、結束來源與階段；任一環境掉落引起的共用停止須逐環境區分自身失敗和牽連中斷，不推測未發生的結果。
- [ ] **T009** [US1] 在 `packages/simulator/src/simulator/utils/lerobot_recorder.py` 接入首筆有效影格位置、有效影格數及匯出事件，記錄略過前五步後的實際起點，保留官方 LeRobot v3 特徵和學生輸入定義。
- [ ] **T010** [US1] 在 `packages/simulator/src/simulator/utils/episode_buffers.py` 提供可由 Recorder 取得的實際成功寫入索引／匯出結果，區分無影格、discard、寫入失敗與成功；索引只在實際保存成功後關聯，不以嘗試序號代替資料索引。
- [ ] **T011** [US1] 串接 `scripts/datagen/generate.py` 與 `packages/simulator/src/simulator/utils/lerobot_recorder.py` 的最後一輪、手動停止、例外與 finalize 路徑；保留未完成嘗試原因，禁止為補數量而把未完成回合標成功或接到下一次 reset。
- [ ] **T012** [US1] 新增 `scripts/analysis/summarize_attempts.py`，依 T004 從紀錄與資料集索引產生嘗試／判成功／寫入／採用四類數量與差額、重複鍵、缺失來源及各環境摘要；發現不一致時輸出可定位的鍵和非零退出碼。
- [ ] **T013** [US1] 依 `docs/entry-level/validation-matrix.md` 執行兩環境一成一敗、交換成功者、受牽連中斷、無影格、末輪、停止與寫入失敗驗收，回讀雙視角與首末列，將逐次預期／實際結果寫入 `docs/entry-level/attempt-tracking-validation.md`，原始證據依 T003 按批次保存，在 `outputs/entry-level/us1/` 彙整摘要與批次索引。
- [ ] **T014** [US1] 在 `docs/data_collection.md` 補上追蹤開關、實際 CLI、恢復與分析命令、失敗分類和資料索引反查範例，引用 T013 證據並明列已驗證的 Recorder／環境數模式及尚未支援的情況。

### US2：工程診斷

前置與順序：US1 通過後，T015–T019 為平行入口；收齊證據後依序 T020→T021→T022。

- [ ] **T019** [P] [US2] 在 `scripts/diagnostics/toy_blocks_manipulation_contact.py` 以原版和 PR #15 獨立任務做對照，讀回碰撞幾何、質量、質心、慣性與接觸材質，保存實際指尖抓取、滑落、整臂搬運、釋放和盒內堆疊證據；不把夾具結果外推為整臂成功率。

### US3：最小交接

前置與順序：T022、T040 完成後交 T023。T024、T025、T041 可並行。收齊 T024 和 T025 後，T026 先定容差再比較，依序做 T027–T029。

- [ ] **T023** [US3] 在 `docs/entry-level/handoff-manifest.md` 登記一段成功示範、一筆失敗嘗試、兩者初始姿態／光照／文字、控制／物理／教師版本、資料索引及本機路徑，標記只供流程試跑，連到 US1 的唯一嘗試鍵。附 #35 已啟用的真值索引或缺值原因。
- [ ] **T025** [P] [US3] 新增 `scripts/diagnostics/toy_blocks_replay.py`，恢復 T023 的初值，分別標出 reset 與首筆狀態，以實際回讀的七軸絕對角度加夾爪重播；沿用 Rollout 的八維展開與控制邏輯，不暗中補送教師額外速度目標。

### US4：教師與正式資料

前置與順序：T029 交接與 T041 量測都通過後，按 T030–T036 比較教師、確認位置覆蓋、凍結資料。

- [ ] **T030** [US4] 在 `docs/entry-level/teacher-baseline.md` 使用官方 State Machine 起點與凍結開發情境跑小批基準，保存所有嘗試、失敗階段、成敗和軌跡；RMPflow 若參與須獨立記版本及控制模式，不混算資料或以避障到位當入盒成功。
- [ ] **T031** [US4] 依 T030 的對準、越盒緣、釋放與等待證據，在 `packages/simulator/src/simulator/datagen/state_machine/toy_blocks_collection.py` 改善一項教師行為；若選用 RMPflow，改於 `scripts/diagnostics/toy_blocks_rmpflow.py` 的隔離入口，並在 `docs/entry-level/teacher-baseline.md` 記錄採用理由及再次八維重播結果。
- [ ] **T032** [US4] 在 `docs/entry-level/position-protocol.md` 依小批可達性、視野、物件間距、抓放與成功篩選結果，決定三顆訓練／驗證區、網格、每格最低筆數、正式資料量與評測回合；按 T006 凍結 train/dev/holdout 清單及雜湊，未有足夠依據則明列停止量產。
- [ ] **T033** [US4] 新增 `scripts/datagen/toy_blocks_sampling.py`，將 T032 的隔離取樣規格轉成各顆相對錄製中心的 pose_ranges，記錄目標、重抽、實際初值和間距；在 `scripts/datagen/generate.py` 加入明確選用入口，不因重抽達上限便把重疊案例當可操作成功。
- [ ] **T034** [US4] 新增 `scripts/analysis/toy_blocks_coverage.py`，依 T032 與實際 LeRobot 首筆欄位產生逐顆格、三顆聯合排列、區外及保留洩漏摘要，並按 US1 嘗試／成功／採用分布分列；於 `docs/entry-level/position-protocol.md` 記錄現有 `ingest → verify → compare` 命令及配套規格位置。
- [ ] **T035** [US4] 依 T032 規格與預算、雙方確認的 #35 欄位分批蒐集正式資料，按教師／物理／控制版本分開保存，執行 T012、T024、T025、T034，將批次索引與未達格寫入 `docs/entry-level/dataset-release.md`，實際資料留在 `datasets/`，不得把失敗嘗試混入成功訓練示範。
- [ ] **T036** [US4] 在 `docs/entry-level/dataset-release.md` 交付教師基準／改進結果、版本、命令、資料與切分清單、覆蓋圖、缺額、失敗摘要和重播證據；確認 #23 可讀回後連同已採用的真值索引凍結版本，擴區與等量補採另列選做，不更動已凍結保留集。

### 收尾與交付

前置與順序：US5 後整理重跑、回歸與里程碑；T046 收齊 T044–T045 證據後完成。

- [ ] **T044** 在 `docs/entry-level/end-to-end-validation.md` 整理可從乾淨環境重跑 US1→US5 的前置條件、實際命令、資料／checkpoint 本機位置及期望輸出，重跑最小追蹤與小樣本交接，明列無法在本機重現的正式實驗，不內嵌完整實作程式。
- [ ] **T046** 在 `docs/entry-level/physical-ai-execution-plan.md` 回填 M0–M5 已完成證據、仍未決參數、失敗結果與下一輪假設，連到各故事交付並整理可供後續 PR 審閱的變更摘要；保留既有文件、排除資料與權重，不主動發布 PR 或遠端留言。

## 03 / 我的交接與協作

- **交給 KamiTing：** T004／T006 契約；T013 追蹤證據；T019 接觸診斷；T023 小樣本；T025 重播證據；T036 正式資料與版本；T042 所需教師對照。
- **向 KamiTing 取得：** T001–T002 版本盤點、T005 驗收矩陣、T020–T022 工程放行、T026–T029 交接結果、T041 量測定義、正式訓練與評測命令及 T045 回歸證據。

雙相機＋九維實測狀態＋文字輸入，八維動作輸出（七軸絕對角度＋夾爪）。通過 #35 驗收的訓練真值可另作輔助監督，不能送入學生策略或取代八維動作。錄製鏈日常修改由 WildPig2077 整合，rollout.py 由 KamiTing 整合；T021／T040 涉及 generate／Recorder 時先約定整合窗口。共享 GPU 的實驗排時段，開發與文件可平行。

驗證以 tasks.md 各任務要求為準；留下命令、版本、結果、未驗證項與下一步。優先本機；本次只產出文件，未啟動模擬、訓練或雲端。

[HTML 版](physical-ai-tasks-wildpig2077.html) · [總覽](physical-ai-execution-plan.html)
