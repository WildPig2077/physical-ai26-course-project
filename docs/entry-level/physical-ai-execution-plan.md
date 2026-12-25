# 積木入盒：PR／Issue 執行規劃

日期：2026-12-22。依本次在專案目錄內執行 `gh pr view`、`gh issue view` 所取得的內文與留言規劃；未重跑來源作者的實驗。

## 分工總覽與平行依賴圖

**本組排程**依交付條件安排，保留 [46 項任務](tasks.md)的原編號與主責。課程評測仍用[官方程式](../../eval/toy_blocks_collection_eval.py)。本圖只表示先後關係，實際進度以驗收證據為準。

- [HTML 依賴圖與總覽](physical-ai-execution-plan.html)：下載後可離線展開節點、查看驗收條件及試勾進度。
- WildPig2077 個人清單：[Markdown](physical-ai-tasks-wildpig2077.md)／[HTML](physical-ai-tasks-wildpig2077.html)。
- KamiTing 個人清單：[Markdown](physical-ai-tasks-kamiting.md)／[HTML](physical-ai-tasks-kamiting.html)。

**K** 代表 KamiTing，**W** 代表 WildPig2077。箭頭指向下一項工作，多條箭頭匯入時需等所有前置完成。分支可並行，同一張 GPU 分時使用。

```mermaid
flowchart TD
  A["K · T001–T002<br/>環境與整合盤點"]
  B["W · T003<br/>批次版本範本"]
  C["K · T005<br/>定義驗收原則"]
  D["W · T004、T006<br/>紀錄與資料切分"]
  SYNC["雙方共同確認 T004–T006<br/>紀錄欄位、驗收條件與情境切分"]
  E["K · T039<br/>指標試算"]
  F["W · T007–T014<br/>逐次追蹤與回讀"]
  G["K · T040<br/>兩端記錄軌跡"]
  H["K · T015–T018<br/>四項工程診斷"]
  I["W · T019<br/>整臂接觸測試"]
  J["K · T020–T022<br/>定位差異、修正與回歸"]
  K["W · T023<br/>試交成功示範與失敗紀錄"]
  L["K · T041<br/>驗證量測方法"]
  M["K · T024<br/>資料回讀"]
  N["W · T025<br/>八維重播"]
  O["K · T026–T029<br/>重播驗收與 IL 試跑"]
  P["W · T030–T031<br/>教師基準與單項改進"]
  Q["W · T032–T036<br/>位置取樣、覆蓋與資料定版"]
  R["K · T037–T038<br/>訓練基準與改進版 IL 模型"]
  S["K · T042–T043<br/>未見位置評測與師生比較"]
  T["K · T045<br/>整合回歸"]
  U["W · T044<br/>端到端重跑"]
  V["W · T046<br/>彙整里程碑與交付結果"]
  A --> C
  B --> D
  C --> SYNC
  D --> SYNC
  SYNC --> E
  SYNC --> F
  E --> G
  F --> G
  F --> H
  F --> I
  H --> J
  I --> J
  G --> K
  J --> K
  K --> L
  K --> M
  K --> N
  M --> O
  N --> O
  L --> P
  O --> P
  P --> Q
  Q --> R
  R --> S
  S --> T
  S --> U
  T --> V
  U --> V
  classDef kami fill:#e6f2ff,stroke:#3877ba,color:#10365f
  classDef wild fill:#fff1de,stroke:#bc6a1e,color:#663609
  class A,C,E,G,H,J,L,M,O,R,S,T kami
  class B,D,F,I,K,N,P,Q,U,V wild
```

- **兩人各自準備。** KamiTing 完成 T001、T002 即可開始 T005，無須等 T003。WildPig2077 完成 T003 後接著做 T004、T006。
- **雙方共同確認 T004–T006 後**，WildPig2077 做 T007–T014，KamiTing 用合成紀錄試算 T039。此時只驗算指標，不產生成績。
- **交樣本前**，T014 和 T039 都完成後接上 T040，統一示範與 Rollout 的計時和軌跡。T022 與 T040 都完成後，WildPig2077 再交 T023 的成功示範和失敗紀錄。
- **比較教師前**，T023 後可分開做 T024、T025 及 T041。T029 確認示範能重播、短訓練和載入，T041 確認成功率分母、完成時間及流暢度算法。兩者都通過才做 T030，讓基準與改進版使用同一套量測。
- **正式訓練前**，等 T036 凍結資料與切分。T038 模型定版後才跑 T042–T043，另列官方與保留情境結果。

| 任務 | 主責 | 工作包 | 交付與必要前置 |
| --- | --- | --- | --- |
| T001–T002 | KamiTing | 本機環境與 PR 整合盤點 | 環境版本、採用差異、回歸指令；與 T003 同時整理。 |
| T003–T004 | WildPig2077 | 批次 manifest 與嘗試紀錄契約 | 版本範本、唯一鍵、結束／寫入／採用語意；T004 與 T005–T006 對齊。 |
| T005 | KamiTing | 共用驗收矩陣 | T001、T002 完成後定義固定命令、必跑場景、未決門檻與停止條件。WildPig2077 複核資料端條件。 |
| T006 | WildPig2077 | 情境與切分契約 | train/dev/holdout、實際初值與雜湊規則；KamiTing 複核評測隔離。 |
| T007–T014 | WildPig2077 | 追蹤 MVP 與資料蒐集生命週期 | 獨自整合 attempt log、generate、Recorder、buffer、摘要及例外驗收，避免兩人同改錄製鏈。 |
| T015–T018 | KamiTing | 成功判定、控制、影像、reset 診斷 | US1 後依 [P] 開發四個獨立入口與證據；可與 T019 同步。 |
| T019 | WildPig2077 | 整臂抓放與接觸診斷 | US1 後比較原版／候選物理，交碰撞、滑落、搬運與堆疊證據。 |
| T020–T022 | KamiTing | 工程彙整、最小修正與回歸 | 收齊 T015–T019 後定位差異；WildPig2077 提供教師端證據，通過才放行交接。 |
| T023 | WildPig2077 | 最小交接包 | T022 工程驗收與 T040 日誌整合完成後，交成功示範、失敗紀錄、初值、版本、索引與軌跡。 |
| T024 | KamiTing | 資料回讀檢查 | T023 後驗雙影像、九維狀態、八維動作與來源。另查 #35 真值對時與用途，和 T025 平行。 |
| T025 | WildPig2077 | 八維重播入口 | T023 後用實際回讀動作重播並交證據；和 T024 平行。 |
| T026–T029 | KamiTing | 交接驗收、短訓練與 checkpoint rollout | 先定容差再比較重播，通過後短訓練與載入；WildPig2077 確認交接結論。 |
| T030–T036 | WildPig2077 | 教師改進、位置規格與正式資料 | T029 與 T041 都通過後，先比較教師基準與單項改進，再取樣、檢查覆蓋並凍結資料。T035 前雙方確認 #35 保留欄位，T036 由 KamiTing 確認可讀回。 |
| T037–T038 | KamiTing | 正式 IL 規格、基準與單項改進 | 須等 US4 資料凍結。可選訓練期輔助監督。定版前只準備設定草稿與資源估算，不產正式訓練成績。 |
| T039 | KamiTing | 成功率、時間與配對分析模組 | T004–T006 確認後用合成紀錄試算，與 WildPig2077 的 T007–T014 平行。 |
| T040–T041 | KamiTing | 量測日誌整合與算法驗收 | T014、T039 完成後協調錄製程式的修改時段，接上 T040。T023 後用樣本與對照案例驗證 T041，通過才開始 T030。 |
| T042–T043 | KamiTing | 公開／保留評測與結果分析 | 模型及量測定版後執行；WildPig2077 提供同 case/repeat 的教師對照軌跡。 |
| T044 | WildPig2077 | 端到端重跑與交付指南 | US5 後整理重跑命令、資料與 checkpoint 位置；KamiTing 提供學生端命令及證據。 |
| T045 | KamiTing | 整合回歸與文件檢查 | 依整合矩陣檢查既有回歸、版本與連結，列失敗和未驗證項。 |
| T046 | WildPig2077 | 里程碑與最終交付摘要 | 收齊交付證據後回填 M0–M5；KamiTing 複核學生與評測結果。 |

T004–T006 共同確認識別鍵、欄位、切分及驗收語意。T026 在比對前選定容差；T036 交付資料、版本、覆蓋與重播證據；T030 前鎖定量測，T042 前鎖定模型。錄製鏈由 WildPig2077 整合，rollout.py 由 KamiTing 整合；T021／T040 涉及 generate／Recorder 時約定整合窗口。正式資料與訓練不因圖中平行排版而跳過驗收。

## 範圍與現況

主線依 [#5](https://github.com/WildPig2077/physical-ai26-course-project/issues/5)：純 IL、三顆積木初始 XY 泛化，分列成功率、完成時間、流暢度。WildPig2077 負責 [#4 教師與示範](https://github.com/WildPig2077/physical-ai26-course-project/issues/4)，KamiTing 負責 [#23 工程對齊、學生訓練與評測](https://github.com/WildPig2077/physical-ai26-course-project/issues/23)。切分、量測與交接條件共同確認。

本次讀取的 9 個 Issue 和 6 個 PR 均為 OPEN；有局部證據不代表已完成整項驗收。原本 `docs/github-pr-issue-summary` 分支無對應 PR，這份規劃另置於 `docs/physical-ai-execution-plan` 分支。既有 `docs/project-status/` 未追蹤文件保留。

## 里程碑與驗收

| 階段 | 工作與依賴 | 完成證據／停止條件 |
| --- | --- | --- |
| M0：規格與版本清單 | 依 #5、[PR #24](https://github.com/WildPig2077/physical-ai26-course-project/pull/24) 整理物理、控制、教師、資料、切分及量測版本。先隔離保留情境。 | 明確區分教師改進、固定資料下學生改進、同情境教師／學生差距；正式採用的參數與理由回填 #5。 |
| M1：工程小批診斷 | 驗證 #2 成功判定、#6 阻尼、#17 雙相機時序、#19 reset 與牆面接觸、#3 碰撞幾何。從此階段開始保留 #18 的全嘗試紀錄。 | 固定初值與命令，能定位第一個分歧；物理、觀測、控制尚未通過的批次只供診斷。 |
| M2：最小交接 | #4 提供一段成功示範、一筆失敗紀錄、初始條件及版本；#23 讀回 LeRobot v3，僅用八維動作重播，再跑短訓練與 checkpoint rollout。 | 來源可追查、首筆時間可對齊、官方八維介面可重現；缺少額外速度目標便無法重現者不進正式資料。 |
| M3：教師與正式資料 | #4 在相同開發情境比較教師改進，驗收實際抓取、滑落、搬運、釋放及穩定入盒，再定資料量與位置網格。 | 分列嘗試、成功、寫入、採用數；提供每顆與聯合排列覆蓋、缺額、回讀重播證據及資料切分。正式資料／訓練前完成物理驗收。 |
| M4：學生基準與改進 | #23 固定已驗收資料、切分、模型基準、預算、種子和選模規則；依開發集先選一項 IL 改動。 | 基準與改進版均有可重跑設定、曲線與自主 rollout；短訓練跑通不等於學生任務已學會。 |
| M5：定版評測 | 模型定版後跑原始公開評測及獨立保留情境；核對教師／學生實際初值、光照、指令。 | 按覆蓋內外與保留類別報成敗；列教師／學生四種成敗組合、配對時間與流暢度、缺測和限制。 |

M1 期間可先準備 M2 的交接格式，T022 與 T040 完成後才交付 T023；正式資料蒐集和訓練須遵守 #3／#5 的物理驗收前提。擴區與等量補採為選做，不綁住主線交付。

## PR 審查與整合順序建議

這是依賴建議，不代表已批准或執行合併。每個 PR 仍需在選定整合版本重跑相關檢查。

| PR | 建議處理 | 還缺什麼 |
| --- | --- | --- |
| [#24 分工與量測](https://github.com/WildPig2077/physical-ai26-course-project/pull/24) | 優先共同核對交接、欄位和分母定義，可與程式修正審查同時進行。 | 這是文件規格，新增的量測與配對尚待實作；待定數值不能當已定案。 |
| [#12 成功判定](https://github.com/WildPig2077/physical-ai26-course-project/pull/12) | 先核對共用盒內幾何、旋轉和邊界測試，再於整合版本做小批保存與回讀。 | 本次不把作者回報的局部零分歧外推為大量資料保證。 |
| [#16 阻尼一致性](https://github.com/WildPig2077/physical-ai26-course-project/pull/16) | 可獨立審查；正式錄製前重啟模擬器並讀回有效阻尼。 | reset 不一定消除舊覆寫；原批次按控制版本隔離，補實際抓放驗收。 |
| [#15 複合碰撞](https://github.com/WildPig2077/physical-ai26-course-project/pull/15) | 保留官方任務，於獨立任務驗收真實指尖、整臂與堆疊。 | 夾具結果不能代替整臂成功率；完成 #3 物理驗收後才凍結正式物理版本。 |
| [#20 RMPflow](https://github.com/WildPig2077/physical-ai26-course-project/pull/20) | 保留為避障診斷與候選教師；先查對準、越盒緣與釋放。 | 七輪一次完成僅為探索證據；移動零接觸不能替代 reset 無穿透，額外速度模式尚須八維回讀重播。 |
| [#21 授權提案](https://github.com/WildPig2077/physical-ai26-course-project/pull/21) | 另依該 PR 的貢獻者同意條件處理。 | 不列為控制、示範及 IL 流程的技術依賴；本規劃不判定法律效力。 |

## 優先開發工作

建議下一個程式工作先切 [#18](https://github.com/WildPig2077/physical-ai26-course-project/issues/18) 的最小追蹤閉環，因為 #4、#23 的交接、覆蓋與量測都需要知道每次嘗試去了哪裡；同時用合成紀錄試算 T039，待 T014 通過再做 #17／#19 的固定命令診斷。

1. 在 `scripts/datagen/generate.py`、Recorder 與 episode buffer 的現有生命週期定位 reset、首筆有效影格、結束、匯出事件，先確認責任邊界再實作。
2. 分析紀錄置於 LeRobot 資料集外，以 `run_id + round_id + env_id` 唯一辨識嘗試，連到寫入索引；用 `case_id + repeat_id` 配對評測。
3. 保存 reset 與首筆局部 XY、結束原因、幾何成功、是否寫入、是否採用及排除原因。未知原因明列待查。
4. 最小驗收覆蓋兩環境一成一敗、交換成功者、單環境掉落牽連另一環境、無有效影格、末輪匯出，核對無漏存、重複與跨環境串接。
5. 再接首次達標步與獨立軌跡；重算時間／流暢度時不得包含下一回合 reset。資料中斷不冒充操作失敗。

以上是工作分解建議，尚未新增 CLI 選項或修改資料格式；正式接口由功能規格與 contracts 定義。

## 共用量測與待定決策

- 有效成功率為 S/(S+F)，逾時屬 F；中止、未執行、缺失另列。官方 S/預定回合數保留，分母為零填 N/A。
- 完成時間從 reset 完成至首次三顆同時符合官方幾何判定，以模擬時間計，包含錄製前等待。成功回合報中位數；直接比較另列雙方皆成功的配對數與差值。
- RMS Jerk 為候選，需先固定實測關節速度取樣率、濾波、差分與區間；先驗靜止、等速、急停及不足樣本，不將缺測當零。
- 正式教師、IL 模型、位置區／網格／最低筆數、資料量、預算、評測回合、重播容差與指標取捨皆依 #5 尚未定案。先用小批證據確認，避免憑空指定門檻。

## 本次驗證與 Spec Kit 狀態

已在 repo 內成功執行 9 次 `gh issue view`、6 次指定編號的 `gh pr view`，並檢查 `gh pr list`、`gh issue list`、Git 狀態、專案指引與本機套件設定。沒有啟動模擬器、錄製、訓練或雲端資源，也未合併或發布 PR。

正式 `speckit-plan` 仍被前置 gate 阻擋：Spec Kit 位於父目錄，`setup-plan.sh --json` 找不到功能目錄；尚無功能 `spec.md`，constitution 仍是空白範本。父目錄和本 repo 均無 `.specify/extensions.yml`，前後 hooks 無項目可執行。

依 `.agents/skills/speckit-plan/SKILL.md` 的「ERROR on gate failures or unresolved clarifications」，本文件是最新 GitHub 內容的執行路線規劃，並非已完成的 Phase 0／Phase 1。要恢復正式流程，先確定功能目錄與功能規格，並填妥 constitution；之後產出 `plan.md`、`research.md`、`data-model.md`、`contracts/` 與 `quickstart.md`。
