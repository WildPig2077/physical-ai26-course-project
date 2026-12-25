# Physical AI 小組協作

## 本組開發與協作規則

以下是小組的工作方式。撰寫文件、Issue 或 PR 時，針對每個項目說明**課程要求或官方預設**、**本組要做的事**及**驗證方式**。附上課程章節或程式路徑。表頭標明數值來源、單位和可否調整。由本組計算的結果要交代公式與分母，提案、範例、待定值及實測結果分開標示。

- 開始前用 `git status -sb` 確認分支與本機修改，優先透過 GitHub CLI 查看相關 PR 和 Issue。先同步工作範圍與驗證方式，保留其他組員的變更。
- **更新執行圖勾選。** 先用 `gh pr list --state all` 核對 GitHub 狀態，再用 `gh pr view <編號>` 查交付內容與驗證證據。依 [任務清單](docs/entry-level/tasks.md)的原有驗收條件，只有已合併且交付符合該任務要求時，才在[執行規劃圖](docs/entry-level/physical-ai-execution-plan.html)預設勾選。待審提案、部分交付或已關閉未合併的 PR 保留未勾選。沿用圖中的原有任務、順序與勾選框，在對應項目附上 PR 連結，並核對預設勾選數及重新開啟頁面後的顯示。
- 新工作從最新的 `origin/main` 開獨立分支，透過 PR 送審。只提交本次需要的檔案，不提交帳密、金鑰、資料集或模型權重，不變更共用密碼。
- **本機優先。** 開發、資料前處理、驗證、測試與小規模實驗盡量在本機完成。依[專案說明](docs/getting_started.md)選擇環境，資料檢視、驗證與訓練用一般環境，錄製、物理測試與 Rollout 用模擬器環境。
- 只有需要大量 GPU 運算或顯存時，才依 [GlowsAI 操作建議](docs/GlowsAI操作建議.md)使用雲端。開機前確認預估用量與釋放負責人，結束後核對備份、主機釋放狀態及實際扣點。
- 每階段用臺灣繁體中文回報變更、驗證結果、未驗證項目與下一步。區分程式預設、實驗提案與實測結果。雲端實驗另附版本、設定及實際扣點。

## Entry Level｜積木入盒（Toy Blocks Collection）

### 課程要求與官方程式

作業章節指課程文件《Robot Learning from Evaluation Feedback》。程式數值請對照所用版本的錄製設定與評測檔。

| 項目 | 課程要求或程式行為 | 本組要做的事 |
|---|---|---|
| 任務與資料（作業 §2.1、§5.4） | 選一個指定任務，蒐集 LeRobot v3 示範並檢視資料。狀態機錄製參數見[錄製指南第 2 節](docs/data_collection.md#2-record-with-the-state-machine) | 已選積木入盒。小批驗收後再大量蒐集，保留各方式占比和資料視覺化 |
| 位置取樣（§5.4.3） | [官方錄製預設](packages/simulator/src/simulator/tasks/toy_blocks_collection/toy_blocks_collection_env_cfg.py)可調，三顆各自中心的 X、Y 各 ±5 cm | 依可達性、視野及抓取空間決定訓練區，記錄每顆中心和偏移 |
| 驗證（§3.5、§5.5） | 至少驗證一個泛化軸，說明規格值的依據。[官方範本](specs/toy_blocks_collection/object_pose.ttl)只定義欄位 | 已選位置泛化（Object Poses／VB-POSE）。本組填各顆 XY 驗證區、格數及每格最低筆數，另查未見排列 |
| 評測（§5.3、§5.7） | [官方公開評測](eval/toy_blocks_collection_eval.py)另設中心，X、Y 各 ±3 cm。60 秒內三顆根節點同時進入盒內指定範圍即成功 | 訓練並以原版評測。放手、完整入盒和穩定性另列為本組品質檢查 |
| 分析與報告（§5.8、§6.4） | 提供規格與覆蓋圖、覆蓋內外成功率、訓練曲線、Rollout 證據及改進前後比較 | 保留原始輸出，按本組自主情境分析失敗，報告選擇取樣與驗證範圍的理由 |

**本組決議。** Entry Level 僅用模仿學習（IL），不做 RL。依 [#5](https://github.com/WildPig2077/physical-ai26-course-project/issues/5) 測試三顆積木的初始 XY 泛化，分列成功率、完成時間與流暢度。固定起始高度、朝向、尺寸、外觀與盒子位置，控制光照和指令分布。

**分工。** [#4](https://github.com/WildPig2077/physical-ai26-course-project/issues/4) 由 WildPig2077 負責教師（Expert）抓放策略、示範品質與位置覆蓋。[#23](https://github.com/WildPig2077/physical-ai26-course-project/issues/23) 由 KamiTing 負責工程對齊、IL 學生模型及自主評測。雙方先確認切分、量測與資料交接條件。

**待小批實測決定。** 正式教師、模型、錄製區、驗證區、網格、最低筆數、預算、重播容差及指標取捨。3 × 3 格、每格五筆是試算範例。RMPflow 是候選教師方案，流暢度暫提議量測七軸 RMS Jerk。

修改生成位置請看[錄製指南](docs/data_collection.md)，修改覆蓋要求請看[位置驗證指南](docs/object_pose.md)。[公開 Rollout](docs/rollout.md) 另讀評測檔。錄製與驗證設定不會改變公開初始位置。私有評測使用不同位置，勿把公開區當成私有範圍。

### 接手任務與交接順序

先從 [46 項任務清單](docs/entry-level/tasks.md)核對交付內容，再依[雙人進度圖](docs/entry-level/physical-ai-execution-plan.md#分工總覽與平行依賴圖)確認主責、前置條件與驗收證據。任務編號按主題分組，執行順序以圖中的箭頭為準。個人清單見 [WildPig2077](docs/entry-level/physical-ai-tasks-wildpig2077.md) 與 [KamiTing](docs/entry-level/physical-ai-tasks-kamiting.md)。

| 交接時點 | 本組安排 |
|---|---|
| 確認共用規格 | T001–T003 備齊後，雙方確認 T004–T006 的逐次紀錄、驗收方法與情境切分。 |
| 準備小樣本 | WildPig2077 做 T007–T014 逐次追蹤，KamiTing 同步用合成紀錄試算 T039。T014 和 T039 完成後接上 T040，統一示範與 Rollout 的計時和軌跡紀錄。T022 工程驗收與 T040 都完成後才交 T023。 |
| 比較教師 | T023 後可並行做 T024 回讀、T025 八維重播和 T041 量測驗證。T029 示範交接與 T041 都通過後才跑 T030 教師基準，讓基準與改進版沿用相同的成功率分母、計時及流暢度算法。 |
| 正式訓練與評測 | T036 凍結資料與切分後才做 T037–T038 正式 IL 訓練。模型定版後做 T042–T043，分列公開與保留情境結果。 |

### 執行與判讀實驗

- **核對執行來源。** 在實際執行的工作目錄查 `git rev-parse HEAD` 和 `git status -sb`，核對啟動腳本選用的工作樹、Python 執行檔、`simulator` 與 Isaac Lab 的載入路徑。若啟動器另選目錄，記錄該目錄的版本與修改。來源不明的結果只供診斷。Windows 舊啟動器的目錄對照見[環境盤點第 2.3 節](docs/entry-level/execution-readiness.md)。
- **確認示範確實寫入。** 用 [generate.py](scripts/datagen/generate.py) 錄製 LeRobot v3 時，以 `--task` 指定任務、`--num_demos` 指定嘗試數、`--lerobot_dataset_repo_id` 指定資料集，並帶上 `--enable_cameras --record --use_lerobot_recorder`。省略 `--record` 不會保存示範。實際保存筆數須回讀核對。
- **讓測試回答原問題。** 先寫明要驗證的行為與可觀察的判據。驗碰撞時用獨立夾具看支撐與接觸，驗阻尼時固定初值與命令比較關節響應。使用 State Machine、RMPflow 或 IL 策略時，分開記錄控制器決策和物理反應。單看入盒成敗無法判定碰撞模型或阻尼是否正確。

### 位置泛化的物理控制變因

本組只研究積木初始 XY。示範蒐集與自主 Rollout 共用下列設定，各組、各回合固定，不隨位置、顏色或抓取結果調整。這是本組選定的模擬條件，無須先取得實物或完成實物校準。

| 控制項目 | 本組固定值 | 選值依據 |
|---|---|---|
| 綠、藍、紅積木及收納盒的質量 | 每件 0.100 kg | 沿用[官方錄製設定](packages/simulator/src/simulator/tasks/toy_blocks_collection/toy_blocks_collection_env_cfg.py)與[公開評測設定](eval/toy_blocks_collection_eval.py) |
| 四件物件的接觸材質 | 共用相同的剛體表面參數，靜摩擦係數 0.5、動摩擦係數 0.5、恢復係數 0，皆無單位 | 沿用 #3 在 Isaac Sim 5.1.0 讀回的 PhysX 形狀材質，同批物件共用，獨立夾具另記材質與接觸設定 |
| 指尖、桌面與外觀 | 固定指尖與桌面的原版接觸材質及混合方式，各物件沿用各自的視覺材質 | 接觸取決於雙方表面，外觀另由視覺資產決定 |

自主測試選用 `HCIS-ToyBlocksCollection-BridgeCompound-SingleArm-v0` 保留凹槽，官方基準沿用 `HCIS-ToyBlocksCollection-SingleArm-v0`。同一組位置實驗固定任務 ID 與資產版本，分開儲存兩版資料。診斷用的 0.2 mm 接觸偏移不得套用為任務預設。

每批先依[工程對齊規格 A 節](docs/entry-level/engineering-alignment.md)核對實際值。若要改動，須另列實驗條件，記錄原因與差異，分開統計。官方公開評測沿用原檔。

### 本組文件索引

以下是組員整理的操作說明。使用與工作分支同版本的文件。遇到數值或要求不一致時，先對照課程原文和對應版本的程式。

| 工作 | 參考文件 | 查閱重點 |
|---|---|---|
| 確認本機可用環境 | [T001 環境盤點](docs/entry-level/execution-readiness.md) | 官方需求、Windows 實測、載入路徑與未驗證項目 |
| 核對整合版本 | [T002 整合矩陣](docs/entry-level/integration-matrix.md) | 已採用的提交、檔案重疊、未採用方案與回歸指令 |
| 蒐集與使用 Ground Truth | [#35 真值規格](docs/entry-level/ground-truth-collection.md) | 依幀驗證標籤。已驗收的訓練真值僅可另作輔助監督，不得送入學生策略或替換八維動作 |
| 第一次接手任務 | [完整實作流程](docs/entry-level/toy-blocks-implementation-guide.html) | 示範蒐集、資料驗證、模型訓練、評測迭代與課程交付要求 |
| 檢查場景與物件 | [環境與場景說明](docs/entry-level/toy-blocks-environment.html) | 相機、物件配置、碰撞幾何與入盒判定 |
| 核對入盒判定 | [入盒幾何與保存驗證](docs/entry-level/toy-blocks-success.md) | 盒座標、旋轉與邊界案例、判定和保存結果 |
| 核對橋形積木碰撞 | [獨立碰撞驗證](docs/entry-level/bridge-collision.md) | 官方與八段任務 ID、凹槽接觸力、支撐、偏心夾持及重跑指令 |
| 核對關節阻尼 | [固定命令重播](docs/entry-level/damping-replay.md) | 示範與 Rollout 的實際阻尼和關節響應 |
| 檢查避牆與抓放 | [RMPflow 診斷](docs/entry-level/rmpflow-wall-test.md) | 後牆接觸、速度目標與八維示範重播的限制 |
| 查官方泛化方法 | [三軸泛化方法比較](docs/entry-level/toy-blocks-generalization-methods.html) | 本組採用 Object Poses，其他兩軸供查閱 |
| 分工、測試與送審 | [開發與協作流程](docs/entry-level/development-workflow.md) | 各類修改的最小測試與 PR 交付內容 |
| 正式蒐集前驗收 | [工程對齊規格](docs/entry-level/engineering-alignment.md) | 物理、視覺、控制、入盒與資料完整性的驗收方法 |
| 設計實驗與解讀結果 | [實驗設計與驗證流程](docs/entry-level/experiment-protocol.md) | XY 偏移換算、保留情境、擴區與等量補採對照、配對成功率 |
| 建立單次實驗紀錄 | [實驗紀錄範本](docs/entry-level/experiment-log-template.md) | 依範本建立副本，保留原檔。批次欄位與證據目錄由 [T003](docs/entry-level/physical-ai-tasks-wildpig2077.md) 統一 |
| 查控制方式與動作欄位 | [機械手臂控制方式](docs/robot-arm-control.md) | 關節與末端控制、絕對目標、相對增量及殘差修正 |

### 本組正式蒐集前的檢查與實驗提案

1. **先做小批次診斷。** 核對[碰撞與實際支撐面（#3）](https://github.com/WildPig2077/physical-ai26-course-project/issues/3)、[雙相機時序（#17）](https://github.com/WildPig2077/physical-ai26-course-project/issues/17)、[重設與移動的後牆接觸（#19）](https://github.com/WildPig2077/physical-ai26-course-project/issues/19)、[示範與 Rollout 的控制參數（#6）](https://github.com/WildPig2077/physical-ai26-course-project/issues/6)、[入盒判定（#2）](https://github.com/WildPig2077/physical-ai26-course-project/issues/2)及 Recorder 保存結果。若抓取依賴不存在的支撐面，即使成功率較高也要修正並重測。
2. **先交一小批。** 組員提供可回讀的成功示範與失敗紀錄。IL 端依[工程對齊 C 節](docs/entry-level/engineering-alignment.md)檢查八維回讀重播，再試跑短訓練與 Rollout。無法重現的示範只供診斷。
3. **驗收後再大量蒐集。** 預先切分訓練、開發與保留測試情境。[逐次記錄（#18）](https://github.com/WildPig2077/physical-ai26-course-project/issues/18) reset 與首筆有效影格的局部 XY、成功判定、保存索引、是否採用及失敗原因。[檢查位置覆蓋（#4）](https://github.com/WildPig2077/physical-ai26-course-project/issues/4)時，分開統計各顆格數與綠、藍、紅的聯合格號。補採後再次排查保留區與保留排列洩漏。
4. **分開比較三個問題。** 依[實驗流程第 4–5 節](docs/entry-level/experiment-protocol.md)比較教師改進前後、固定資料的學生改進前後、定版教師與學生的差距。擴區及等量補採為選做，僅用訓練和開發結果調整方案。
5. **保留官方基準。** 維持[公開評測程式](eval/toy_blocks_collection_eval.py)與共用 USD 原版，物理修正使用獨立配置。分開回報公開評測成績、自主測試與示範釋放後的穩定入盒結果。列出成功數、有效回合數、中止數及各項分母。
