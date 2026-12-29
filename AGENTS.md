# Physical AI 小組協作

[文件總覽](docs/README.md) · [Entry Level 工作索引](docs/entry-level/README.md) · [Advanced Level 任務設計](docs/advanced-level/README.md)

## 本組開發與協作規則

以下是小組的工作方式。撰寫文件、Issue 或 PR 時，針對每個項目說明**課程要求或官方預設**、**本組要做的事**及**驗證方式**。附上課程章節或程式路徑。表頭標明數值來源、單位和可否調整。由本組計算的結果要交代公式與分母，提案、範例、待定值及實測結果分開標示。

- 開始前用 `git status -sb` 確認分支與本機修改，優先透過 GitHub CLI 查看相關 PR 和 Issue。先同步工作範圍與驗證方式，保留其他組員的變更。
- 新工作從最新的 `origin/main` 開獨立分支，透過 PR 送審。只提交本次需要的檔案，不提交帳密、金鑰、資料集或模型權重，不變更共用密碼。
- **本機優先。** 開發、資料前處理、驗證、測試與小規模實驗盡量在本機完成。依[專案說明](docs/getting_started.md)選擇環境，資料檢視、驗證與訓練用一般環境，錄製、物理測試與 Rollout 用模擬器環境。
- 只有需要大量 GPU 運算或顯存時，才依 [GlowsAI 操作建議](docs/GlowsAI操作建議.md)使用雲端。開機前確認預估用量與釋放負責人，結束後核對備份、主機釋放狀態及實際扣點。
- 每完成一段工作，將可回查的程式、文件或去識別結果分段提交到 GitHub，並更新[專案交接](HANDOFF.md)的日期、結論、證據連結、限制與下一步。主線數字或工作重點改變時同步[首頁摘要](README.md)。區分已合併基準、試驗分支與重複量測，保留失敗結果。
- 每階段用臺灣繁體中文回報變更、驗證結果、未驗證項目與下一步。區分程式預設、實驗提案與實測結果。雲端實驗另附版本、設定及實際扣點。

### 先確認影響範圍

- 只改一個任務時，沿用[新增任務指南](docs/adding_new_task.md)的目錄與註冊方式。任務專屬設定和成功條件跟著該任務維護，文件按階段索引。
- 改到共用錄製、模擬或驗證工具時，列出受影響的任務，分別回報新功能測試和既有任務回歸。只改文件時，檢查相對連結、頁內跳轉及展示檔案即可。
- 同時呈現兩階段的數據時，分列任務、成功判準、樣本數和結果。保留 Entry 的公開評測、配對對照與移盒測試各自的分母。

## Advanced Level｜自訂任務

**課程要求（§2.2、§6.4）**　在模擬中設計原創任務，實作場景與成功檢查，調整學習流程，擴充本體論驗證工具並驗證資料。提供可重現的程式、設定、評測協定與清單。

**本組工作方式**　從 [Advanced 文件入口](docs/advanced-level/README.md)連到該任務的設計、實驗設定及證據。將方案、已實作功能和實測結果分開標示。Entry 的 IL 限制、入盒判定、取樣範圍及 A–H／T 編號只適用於積木入盒。

**驗證方式**　用成功、失敗和邊界案例檢查判定，再以已知覆蓋和缺口的資料測試驗證工具。依[重現清單](docs/advanced-level/README.md#重現清單)記錄版本、種子、資料切分與結果。

## Entry Level｜積木入盒（Toy Blocks Collection）

### 課程要求與官方程式

作業章節指課程文件《Robot Learning from Evaluation Feedback》。程式數值請對照所用版本的錄製設定與評測檔。

| 項目 | 課程要求或程式行為 | 本組要做的事 |
|---|---|---|
| 任務與資料（作業 §2.1、§5.4） | 選一個指定任務，蒐集 LeRobot v3 示範並檢視資料。狀態機錄製參數見[錄製指南第 2 節](docs/data_collection.md#2-record-with-the-state-machine) | 已選積木入盒。小批驗收後再大量蒐集，保留各方式占比和資料視覺化 |
| 位置取樣（§5.4.3） | [官方錄製預設](packages/simulator/src/simulator/tasks/toy_blocks_collection/toy_blocks_collection_env_cfg.py)可調，三顆各自中心的 X、Y 各 ±5 cm | 依可達性、視野及抓取空間決定訓練區，記錄每顆中心和偏移 |
| 驗證（§3.5、§5.5） | 至少驗證一個泛化軸，說明規格值的依據。[官方範本](specs/toy_blocks_collection/object_pose.ttl)只定義欄位 | 已選位置泛化（Object Poses／VB-POSE）。本組另核對收納盒 XY、積木與盒位組合及成功示範覆蓋 |
| 評測（§5.3、§5.7） | [官方公開評測](eval/toy_blocks_collection_eval.py)另設中心，X、Y 各 ±3 cm。60 秒內三顆根節點同時進入盒內指定範圍即成功 | 訓練並以原版評測。放手、完整入盒和穩定性另列為本組品質檢查 |
| 分析與報告（§5.8、§6.4） | 提供規格與覆蓋圖、覆蓋內外成功率、訓練曲線、Rollout 證據及改進前後比較 | 保留原始輸出，按本組自主情境分析失敗，報告選擇取樣與驗證範圍的理由 |

**本組決議。** Entry Level 僅用模仿學習（IL），不做 RL。依 [#5](https://github.com/WildPig2077/physical-ai26-course-project/issues/5) 測試三顆積木與收納盒的初始 XY 泛化。保留固定盒位基準，依[取樣提案](docs/entry-level/position-sampling-proposal.md)分組，只改指定 XY，固定初始高度、朝向、尺寸、外觀，控制光照和指令分布。任務途中盒位改變另測動態適應。分列成功率、完成時間與流暢度。

**分工。** [#4](https://github.com/WildPig2077/physical-ai26-course-project/issues/4) 由 WildPig2077 負責教師（Expert）抓放策略、示範品質與位置覆蓋。[#23](https://github.com/WildPig2077/physical-ai26-course-project/issues/23) 由 KamiTing 負責工程對齊、IL 學生模型及自主評測。雙方先確認切分、量測與資料交接條件。

**待小批實測決定。** 正式教師、模型、錄製區、驗證區、網格、最低筆數、預算、重播容差及指標取捨。3 × 3 格、每格五筆是試算範例。RMPflow 是候選教師方案，流暢度暫提議量測七軸 RMS Jerk。

修改生成位置請看[錄製指南](docs/data_collection.md)，修改覆蓋要求請看[位置驗證指南](docs/object_pose.md)。[公開 Rollout](docs/rollout.md) 另讀評測檔。錄製與驗證設定不會改變公開初始位置。私有評測使用不同位置，勿把公開區當成私有範圍。

### 接手任務與交接順序

- **更新執行圖勾選。** 先用 `gh pr list --state all` 核對 GitHub 狀態，再用 `gh pr view <編號>` 查交付內容與驗證證據。依 [任務清單](docs/entry-level/tasks.md)的原有驗收條件，只有已合併且交付符合該任務要求時，才在[執行規劃圖](docs/entry-level/progress/physical-ai-execution-plan.html)預設勾選。待審提案、部分交付或已關閉未合併的 PR 保留未勾選。保留 A–H 分工、原 T 編號及勾選框，對應項目附 PR 連結。同步驗收細項與個人清單，核對總數、個人小計及重新開啟後的預設勾選。

先看[雙人進度圖](docs/entry-level/progress/physical-ai-execution-plan.md#分工總覽與平行依賴圖)的八項工作，再查[驗收細項](docs/entry-level/tasks.md)的原 T 編號。個人清單見 [WildPig2077](docs/entry-level/progress/physical-ai-tasks-wildpig2077.md) 與 [KamiTing](docs/entry-level/progress/physical-ai-tasks-kamiting.md)。

A 工程對齊、B 資料蒐集系統、C 教師最佳化與 D 學生模型可同步準備。下表列出三次共同確認的條件。

| 交接時點 | 本組安排 |
|---|---|
| 共用規格 | 確認 T003–T006 後，WildPig2077 追蹤錄製（T007–T014），KamiTing 用合成紀錄試算 T039。T014 後做整合診斷，T014、T039 完成後接 T040。 |
| E 小批交接 | T022、T040 通過後交 T023。T024、T025、T041 可並行。T026 重播通過後，用 D 的介面試訓、載入（T027–T028）。T029、T041 都通過後再正式比較教師（T030–T031）。 |
| F 資料定版 | 教師及取樣條件確定後正式蒐集。雙方確認 T036 的資料、切分與回讀，才做 G 的正式 IL 訓練。模型定版後做 H 的公開與保留評測、回歸及交付。 |

### 執行與判讀實驗

- **核對執行來源。** 在實際執行的工作目錄查 `git rev-parse HEAD` 和 `git status -sb`，核對啟動腳本選用的工作樹、Python 執行檔、`simulator` 與 Isaac Lab 的載入路徑。若啟動器另選目錄，記錄該目錄的版本與修改。來源不明的結果只供診斷。Windows 舊啟動器的目錄對照見[環境盤點第 2.3 節](docs/entry-level/execution-readiness.md)。
- **確認示範確實寫入。** 用 [generate.py](scripts/datagen/generate.py) 錄製 LeRobot v3 時，以 `--task` 指定任務、`--num_demos` 指定嘗試數、`--lerobot_dataset_repo_id` 指定資料集，並帶上 `--enable_cameras --record --use_lerobot_recorder`。省略 `--record` 不會保存示範。實際保存筆數須回讀核對。
- **讓測試回答原問題。** 先寫明要驗證的行為與可觀察的判據。驗碰撞時用獨立夾具看支撐與接觸，驗阻尼時固定初值與命令比較關節響應。使用 State Machine、RMPflow 或 IL 策略時，分開記錄控制器決策和物理反應。單看入盒成敗無法判定碰撞模型或阻尼是否正確。

### 位置泛化的物理控制變因

積木或盒位改變時，物理參數仍須一致。示範蒐集與自主 Rollout 共用下列設定，各組、各回合固定，不隨位置、顏色或抓取結果調整。這是本組選定的模擬條件，無須先取得實物或完成實物校準。

| 控制項目 | 本組固定值 | 選值依據 |
|---|---|---|
| 綠、藍、紅積木及收納盒的質量 | 每件 0.100 kg | 沿用[官方錄製設定](packages/simulator/src/simulator/tasks/toy_blocks_collection/toy_blocks_collection_env_cfg.py)與[公開評測設定](eval/toy_blocks_collection_eval.py) |
| 四件物件的接觸材質 | 共用相同的剛體表面參數，靜摩擦係數 0.5、動摩擦係數 0.5、恢復係數 0，皆無單位 | 沿用 #3 在 Isaac Sim 5.1.0 讀回的 PhysX 形狀材質，同批物件共用，獨立夾具另記材質與接觸設定 |
| 指尖、桌面與外觀 | 固定指尖與桌面的原版接觸材質及混合方式，各物件沿用各自的視覺材質 | 接觸取決於雙方表面，外觀另由視覺資產決定 |

自主測試選用 `HCIS-ToyBlocksCollection-BridgeCompound-SingleArm-v0` 保留凹槽，官方基準沿用 `HCIS-ToyBlocksCollection-SingleArm-v0`。同一組位置實驗固定任務 ID 與資產版本，分開儲存兩版資料。診斷用的 0.2 mm 接觸偏移不得套用為任務預設。

每批先依[工程對齊規格 A 節](docs/entry-level/engineering-alignment.md)核對實際值。若要改動，須另列實驗條件，記錄原因與差異，分開統計。官方公開評測沿用原檔。

### 本組文件索引

從[文件總覽](docs/README.md)查課程指南，從[積木入盒工作索引](docs/entry-level/README.md)依 A–H 找規格、教學和實測。使用與工作分支同版本的文件。遇到數值或要求不一致時，先對照課程原文和對應版本的程式。

- 修改前依[開發與協作流程](docs/entry-level/development-workflow.md)確認最小測試與 PR 交付內容。
- 開始一批實驗時，複製 [T003 紀錄範本](docs/entry-level/experiment-log-template.md)，保留原檔。依 [T004 逐次紀錄規則](docs/entry-level/attempt-record-contract.md)追蹤各次嘗試。
- 驗收前核對 [T005 共用驗收矩陣](docs/entry-level/validation-matrix.md)，分清[既有診斷](docs/entry-level/README.md#查證實測與版本)和本次執行的證據。

依 [#35 真值規格](docs/entry-level/ground-truth-collection.md)逐幀驗證標籤。已驗收的訓練真值僅可另作輔助監督，不得送入學生策略或替換八維動作。

### 本組正式蒐集前的檢查與實驗提案

1. **先做小批次診斷。** 核對[碰撞與實際支撐面（#3）](https://github.com/WildPig2077/physical-ai26-course-project/issues/3)、[雙相機時序（#17）](https://github.com/WildPig2077/physical-ai26-course-project/issues/17)、[重設與移動的後牆接觸（#19）](https://github.com/WildPig2077/physical-ai26-course-project/issues/19)、[示範與 Rollout 的控制參數（#6）](https://github.com/WildPig2077/physical-ai26-course-project/issues/6)、[入盒判定（#2）](https://github.com/WildPig2077/physical-ai26-course-project/issues/2)及 Recorder 保存結果。若抓取依賴不存在的支撐面，即使成功率較高也要修正並重測。
2. **先交一小批。** 組員提供可回讀的成功示範與失敗紀錄。IL 端依[工程對齊 C 節](docs/entry-level/engineering-alignment.md)檢查八維回讀重播，再試跑短訓練與 Rollout。無法重現的示範只供診斷。
3. **驗收後再大量蒐集。** 預先切分訓練、開發與保留測試情境。[逐次記錄（#18）](https://github.com/WildPig2077/physical-ai26-course-project/issues/18) reset 與首筆有效影格的局部 XY、成功判定、保存索引、是否採用及失敗原因。[檢查位置覆蓋（#4）](https://github.com/WildPig2077/physical-ai26-course-project/issues/4)時，分列各顆格數、綠藍紅聯合格號、盒位及兩者組合，核對篩選前後的相對位置與釋放分布。補採後再次排查保留區與保留排列洩漏。
4. **分開比較三個問題。** 依[實驗流程第 4–5 節](docs/entry-level/experiment-protocol.md)比較教師改進前後、固定資料的學生改進前後、定版教師與學生的差距。擴區及等量補採為選做，僅用訓練和開發結果調整方案。
5. **保留官方基準。** 維持[公開評測程式](eval/toy_blocks_collection_eval.py)與共用 USD 原版，物理修正使用獨立配置。分開回報公開評測成績、自主測試與示範釋放後的穩定入盒結果。列出成功數、有效回合數、中止數及各項分母。
