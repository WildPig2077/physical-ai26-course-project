# KamiTing 個人任務清單

主責：工程、學生訓練與評測交付。

目標：從固定命令定位工程差異，到固定資料比較學生並交付可重跑評測。

共 23 項主責任務，皆尚未執行；此清單為本次分工建議。完整要求沿用 [tasks.md](tasks.md)，分工總覽見 [執行規劃](physical-ai-execution-plan.md)／[依賴圖](physical-ai-execution-plan.html)。

## 01 / 我的執行順序與平行窗口

- **先盤點再定義驗收。** 完成 T001、T002 即可開始 T005，無須等 WildPig2077 的 T003。等 T004、T006 備妥後再一起複核。
- **工程階段：** 共用規則確定後做 T039 指標試算。T014 後與組員排定 T040 的整合時段，同期做 T015–T018。收齊 T019 後完成 T020–T022。
- **交接階段：** T022 和 T040 完成後接收 T023。做 T024 回讀與 T041 量測驗證，組員做 T025 重播。回讀、重播都有證據後做 T026–T029。
- **資料與訓練階段：** 交付 T029 與 T041 的驗收結果，讓組員開始 T030。T036 資料定版後執行 T037–T038，模型定版後再做 T042–T043。

## 02 / 我的逐項任務

每項保留原始任務要求與路徑；依階段前置條件執行。

### 環境與版本準備

前置與順序：現在可整理；T001–T002 與 T003 可由兩人平行進行。

- [ ] **T001** 依 `AGENTS.md`、`docs/getting_started.md`、`pyproject.toml` 與 `requirements-sim.txt` 核對本機一般／模擬環境的 Python、LeRobot、Isaac Sim、Isaac Lab 與 GPU 可用性，把已確認版本和無法執行項目寫入 `docs/entry-level/execution-readiness.md`。
- [ ] **T002** 核對 PR #12、#15、#16、#20、#24 的採用 commit、變更檔案與目前分支差異，在 `docs/entry-level/integration-matrix.md` 列出可獨立整合項、衝突、未採用項及對應回歸指令；保留官方 eval 與原資產，合併操作另依協作規則處理。

### 共用紀錄、驗收與切分

T005 只需先完成 T001、T002。雙方共同確認 T004–T006 後，才開始 T039 與 T007–T014。

- [ ] **T005** 在 `docs/entry-level/validation-matrix.md` 列出各故事的固定初值、命令及必跑場景，明訂診斷資料與正式資料的隔離、官方與自主條件的區分；將重播容差、物理採用、模型、資料量及量測算法列入有負責人和依據的決策表，未決項明列禁止擴大量產的條件。

### US2：工程診斷

前置與順序：US1 通過後，T015–T019 為平行入口；收齊證據後依序 T020→T021→T022。

- [ ] **T015** [P] [US2] 在 `docs/entry-level/toy-blocks-success.md` 複查 PR #12 的旋轉、邊界、單顆出界與小批保存，執行採用版本的 `tests/test_toy_blocks_success.py` 並與原始 `eval/toy_blocks_collection_eval.py` 比對；若該測試尚不存在先依 T002 記錄整合缺口，禁止宣告通過。
- [ ] **T016** [P] [US2] 在 `scripts/diagnostics/toy_blocks_control_alignment.py` 建立固定八維命令對照，讀回兩端初始化、第一動作、抓取和 reset 後的有效阻尼／剛性／力矩與速度限制；原版覆寫與共用設定分開記錄，不用模型或 IK 差異代替控制比較。
- [ ] **T017** [P] [US2] 在 `scripts/diagnostics/toy_blocks_observation_timing.py` 以移動、停住、閉爪、開爪的固定命令記雙相機更新步號、步進前九維狀態、八維動作和步進後姿態；保留兩端原 reset 行為，換前後回合物件位置查殘影，避免以靜止同圖推定無新幀。保留各相機拍攝步與當下外參，供 #35 投影核對。
- [ ] **T018** [P] [US2] 在 `scripts/diagnostics/toy_blocks_reset_contact.py` 固定機座、實體牆與控制設定，只調初始關節角度，重複比較原版／候選的全連桿穿透、接觸、首步角度／速度及穩定性，記錄相同物件條件下雙相機首幀；不得透過移除實體牆作為正式修正。
- [ ] **T020** [US2] 執行 T016–T019，把有效參數、雙視角逐步對照、首次分歧與 reset 差異寫入 `docs/entry-level/engineering-diagnostics.md`，原始證據依 T003 按批次保存，在 `outputs/entry-level/us2/` 彙整摘要與批次索引；將候選物理／姿態是否採用、未決項和正式批次 gate 回填 T005。
- [ ] **T021** [US2] 只對 T020 可重現且已定位的差異，在 `packages/simulator/src/simulator/datagen/state_machine/toy_blocks_collection.py`、`packages/simulator/src/simulator/utils/lerobot_recorder.py`、`scripts/rollout.py` 或獨立任務設定實作最小修正；於 `docs/entry-level/engineering-diagnostics.md` 逐項列修改路徑，無需修正者記錄理由，保留官方 eval 和原資產。
- [ ] **T022** [US2] 依 T005 重跑受 T021 影響的固定命令、首幀、控制與接觸場景，並執行 `tests/test_episode_buffers.py`、`tests/test_rollout_wiring.py` 及採用 PR 的相關既有檢查，在 `docs/entry-level/engineering-diagnostics.md` 記錄結果；只對已驗證版本放行正式蒐集。

### US3：最小交接

前置與順序：T022、T040 完成後交 T023。T024、T025、T041 可並行。收齊 T024 和 T025 後，T026 先定容差再比較，依序做 T027–T029。

- [ ] **T024** [P] [US3] 新增 `scripts/analysis/validate_handoff.py`，按 T023 清單讀回 LeRobot v3 雙影像、九維實測狀態、八維動作、文字、物件欄位與首末影格；檢查維度、有限值、索引／來源與時間對應，分開驗證 #35 影格與事件對應。拒絕將真值、教師額外速度或未來影格當學生輸入或八維動作。
- [ ] **T026** [US3] 在 `docs/entry-level/replay-acceptance.md` 先依 US2 量測選定軌跡、末端、夾爪與物件偏差的容差和比對區間，再用 T024 回讀與 T025 重播的證據比較原教師與八維重播的抓取／釋放／入盒，RMPflow 額外速度依賴者只列診斷，未通過不得採用。
- [ ] **T027** [US3] 在 `docs/entry-level/il-smoke-run.md` 依 `docs/lerobot_training.md` 選一個現有雙相機、九維狀態、八維動作相容的 IL 模型，列出小樣本、seed、短步數、本機輸出及不推送設定並執行短訓練；保留實際設定與退出結果，模型只是流程試跑選擇。
- [ ] **T028** [US3] 依 `docs/rollout.md` 用 T027 checkpoint 執行 `scripts/rollout.py`，核對 processor、輸入維度、八維輸出及 episode 結束，將命令、成敗、缺檔和異常寫入 `docs/entry-level/il-smoke-run.md`，停用外部真值讀取，不改官方公開評測。
- [ ] **T029** [US3] 在 `docs/entry-level/handoff-manifest.md` 彙整 T024–T028 的回讀／重播／短訓練／載入結果與雙方交接判定，依 `outputs/entry-level/us3/` 的批次索引引用各批原始證據；未通過時列可重現原因及回到 US2 或教師修正的入口。

### US5：學生、量測與評測

前置與順序：T004–T006 後做 T039，與 T014 匯合後做 T040。T023 後驗證 T041。T036 後做 T037、T038，定版模型沿用相同量測做 T042、T043。

- [ ] **T037** [US5] 在 `docs/entry-level/il-experiment-protocol.md` 依 US3 相容性與本機資源選定正式基準模型，凍結資料／切分版本、預算、seed 組與選模規則；以官方觀測和八維動作為基準。依開發集選一項改動，可選 #35 已驗收的訓練標籤作輔助監督。鎖定容許取捨，不用保留測試選值。
- [ ] **T038** [US5] 按 T037 執行基準與單項改進訓練，將實際命令、超參數、曲線、訓練步數、時間、checkpoint 路徑與中止記錄寫入 `docs/entry-level/il-training-results.md`，權重留在 `outputs/train/`；資源不足先降低已記錄的試跑規模或明列未執行，不自行開雲端。若採輔助監督，記錄來源、損失、權重與有效比例，停用外部標籤後驗證自主執行。
- [ ] **T039** [P] [US5] 新增 `scripts/analysis/toy_blocks_metrics.py`，以 US1 契約計算 S/(S+F) 並另列官方 S/R、中止與缺失；由 reset 至首次達標算模擬時間；以 `case_id + repeat_id` 和實際條件核對配對，時間／流暢度只比較雙方都成功且有量測者，零分母與不足樣本填 N/A。
- [ ] **T040** [US5] 在 `packages/simulator/src/simulator/utils/rollout_log.py` 與 `scripts/rollout.py` 增補相容的資料集外情境鍵、開始／首次達標／結束步及獨立軌跡連結；教師端在 `scripts/datagen/generate.py` 使用同一時鐘語意，保留既有日誌讀取相容性，不把分析真值送入策略。
- [ ] **T041** [US5] 在 `docs/entry-level/metrics-validation.md` 先用靜止、等速、急停及不足樣本核對 RMS Jerk 候選，決定並凍結七軸實測速度的取樣、濾波、二階差分和起訖；以成功／逾時／牽連中止三筆驗證分母與計時，透過 T039 重算並檢查未接入下一回合 reset。
- [ ] **T042** [US5] 模型定版後依 `docs/entry-level/il-experiment-protocol.md` 執行原始 `eval/toy_blocks_collection_eval.py` 與獨立保留情境 rollout，以相同 case/repeat 實際條件取得教師對照，依 T003 按批次保存原始日誌、軌跡和失敗片段，在 `outputs/entry-level/us5/` 彙整摘要與批次索引，不改官方判定或用保留結果重選模型。
- [ ] **T043** [US5] 在 `docs/entry-level/il-evaluation-results.md` 用 T039 彙整覆蓋內外、保留類別、教師／學生四種成敗組合、成功率、成功時間中位數、雙方成功配對差值與數量、流暢度、缺測／不配對原因及成本；未做控制實驗不得把學生改善歸因於教師改善。

### 收尾與交付

前置與順序：US5 後整理重跑、回歸與里程碑；T046 收齊 T044–T045 證據後完成。

- [ ] **T045** 依 `docs/entry-level/integration-matrix.md` 執行採用變更對應的既有回歸檢查及文件連結／空白檢查，對照原始官方 eval、資產與版本清單，將失敗、基準可重現問題和未驗證項寫入 `docs/entry-level/execution-readiness.md`。

## 03 / 我的交接與協作

- **交給 WildPig2077：** T001–T002 盤點；T005 驗收條件；T020–T022 工程版本與放行證據；T024／T026–T029 交接結果；T041 量測定義；訓練、評測設定與命令；T045 回歸證據。
- **向 WildPig2077 取得：** T004／T006 契約、US1 追蹤紀錄、T019 接觸證據、T023 樣本及初值、T025 重播結果、T036 正式資料／切分／版本，以及同 case/repeat 的教師對照軌跡。

雙相機＋九維實測狀態＋文字輸入，八維動作輸出（七軸絕對角度＋夾爪）。通過 #35 驗收的訓練真值可另作輔助監督，不能送入學生策略或取代八維動作。錄製鏈日常修改由 WildPig2077 整合，rollout.py 由 KamiTing 整合；T021／T040 涉及 generate／Recorder 時先約定整合窗口。共享 GPU 的實驗排時段，開發與文件可平行。

驗證以 tasks.md 各任務要求為準；留下命令、版本、結果、未驗證項與下一步。優先本機；本次只產出文件，未啟動模擬、訓練或雲端。

[HTML 版](physical-ai-tasks-kamiting.html) · [總覽](physical-ai-execution-plan.html)
