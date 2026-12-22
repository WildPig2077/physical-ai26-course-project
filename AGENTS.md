# Physical AI 小組協作

## 本組開發與協作規則

以下是小組的工作方式。撰寫文件、Issue 或 PR 時，針對每個項目說明**課程要求或官方預設**、**本組要做的事**及**驗證方式**。附上課程章節或程式路徑。表頭標明數值來源、單位和可否調整。由本組計算的結果要交代公式與分母，提案、範例、待定值及實測結果分開標示。

- 開始前用 `git status -sb` 確認分支與本機修改，優先透過 GitHub CLI 查看相關 PR 和 Issue。先同步工作範圍與驗證方式，保留其他組員的變更。
- 新工作從最新的 `origin/main` 開獨立分支，透過 PR 送審。只提交本次需要的檔案，不提交帳密、金鑰、資料集或模型權重，不變更共用密碼。
- **本機優先。** 開發、資料前處理、驗證、測試與小規模實驗盡量在本機完成。依[專案說明](docs/getting_started.md)選擇環境，資料檢視、驗證與訓練用一般環境，錄製、物理測試與 Rollout 用模擬器環境。
- 只有需要大量 GPU 運算或顯存時，才依 [GlowsAI 操作建議](docs/GlowsAI操作建議.md)使用雲端。開機前確認預估用量與釋放負責人，結束後核對備份、主機釋放狀態及實際扣點。
- 每階段用臺灣繁體中文回報變更、驗證結果、未驗證項目與下一步。區分程式預設、實驗提案與實測結果。雲端實驗另附版本、設定及實際扣點。

- 請不要主動發PR到 `main`，也不要直接在 `main` 上修改。若想要做PR或在 `main` 上修改，請先詢問過使用者或專案負責人，並在 PR 中說明修改內容與原因。

## Entry Level｜積木入盒（Toy Blocks Collection）

### 課程要求與官方程式

作業章節指課程文件《Robot Learning from Evaluation Feedback》。程式數值請對照所用版本的錄製設定與評測檔。

| 項目 | 課程要求或程式行為 | 本組要做的事 |
|---|---|---|
| 任務與資料（作業 §2.1、§5.4） | 選一個指定任務，用 `--use_lerobot_recorder` 蒐集 LeRobot v3，檢視資料 | 已選積木入盒。小批驗收後再大量蒐集，保留各方式占比和資料視覺化 |
| 位置取樣（§5.4.3） | [官方錄製預設](packages/simulator/src/simulator/tasks/toy_blocks_collection/toy_blocks_collection_env_cfg.py)可調，三顆各自中心的 X、Y 各 ±5 cm | 依可達性、視野及抓取空間決定訓練區，記錄每顆中心和偏移 |
| 驗證（§3.5、§5.5） | 至少驗證一個泛化軸，說明規格值的依據。[官方範本](specs/toy_blocks_collection/object_pose.ttl)只定義欄位 | 已選位置泛化（Object Poses／VB-POSE）。本組填各顆 XY 驗證區、格數及每格最低筆數，另查未見排列 |
| 評測（§5.3、§5.7） | [官方公開評測](eval/toy_blocks_collection_eval.py)另設中心，X、Y 各 ±3 cm。60 秒內三顆根節點同時進入盒內指定範圍即成功 | 訓練並以原版評測。放手、完整入盒和穩定性另列為本組品質檢查 |
| 分析與報告（§5.8、§6.4） | 提供規格與覆蓋圖、覆蓋內外成功率、訓練曲線、Rollout 證據及改進前後比較 | 保留原始輸出，按本組自主情境分析失敗，報告選擇取樣與驗證範圍的理由 |

**本組決議。** Entry Level 僅用模仿學習（IL），不做 RL。依 [#5](https://github.com/WildPig2077/physical-ai26-course-project/issues/5) 測試三顆積木的初始 XY 泛化，分列成功率、完成時間與流暢度。固定起始高度、朝向、尺寸、外觀與盒子位置，控制光照和指令分布。

**分工。** [#4](https://github.com/WildPig2077/physical-ai26-course-project/issues/4) 由 WildPig2077 負責教師（Expert）抓放策略、示範品質與位置覆蓋。[#23](https://github.com/WildPig2077/physical-ai26-course-project/issues/23) 由 KamiTing 負責工程對齊、IL 學生模型及自主評測。雙方先確認切分、量測與資料交接條件。

**待小批實測決定。** 正式教師、模型、錄製區、驗證區、網格、最低筆數、預算、重播容差及指標取捨。3 × 3 格、每格五筆是試算範例。RMPflow 是候選教師方案，流暢度暫提議量測七軸 RMS Jerk。

修改生成位置請看[錄製指南](docs/data_collection.md)，修改覆蓋要求請看[位置驗證指南](docs/object_pose.md)。[公開 Rollout](docs/rollout.md) 另讀評測檔。錄製與驗證設定不會改變公開初始位置。私有評測使用不同位置，勿把公開區當成私有範圍。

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
| 第一次接手任務 | [完整實作流程](docs/entry-level/toy-blocks-implementation-guide.html) | 示範蒐集、資料驗證、模型訓練、評測迭代與課程交付要求 |
| 檢查場景與物件 | [環境與場景說明](docs/entry-level/toy-blocks-environment.html) | 相機、物件配置、碰撞幾何與入盒判定 |
| 核對橋形積木碰撞 | [獨立碰撞驗證](docs/entry-level/bridge-collision.md) | 官方與八段任務 ID、凹槽接觸力、支撐、偏心夾持及重跑指令 |
| 查官方泛化方法 | [三軸泛化方法比較](docs/entry-level/toy-blocks-generalization-methods.html) | 本組採用 Object Poses，其他兩軸供查閱 |
| 分工、測試與送審 | [開發與協作流程](docs/entry-level/development-workflow.md) | 各類修改的最小測試與 PR 交付內容 |
| 正式蒐集前驗收 | [工程對齊規格](docs/entry-level/engineering-alignment.md) | 物理、視覺、控制、入盒與資料完整性的驗收方法 |
| 設計實驗與解讀結果 | [實驗設計與驗證流程](docs/entry-level/experiment-protocol.md) | XY 偏移換算、保留情境、擴區與等量補採對照、配對成功率 |
| 建立單次實驗紀錄 | [實驗紀錄範本](docs/entry-level/experiment-log-template.md) | 複製到 `outputs/experiments/<RUN_ID>/log.md`，保留原範本 |
| 查控制方式與動作欄位 | [機械手臂控制方式](docs/robot-arm-control.md) | 關節與末端控制、絕對目標、相對增量及殘差修正 |

### 本組正式蒐集前的檢查與實驗提案

1. **先做小批次診斷。** 核對[碰撞與實際支撐面（#3）](https://github.com/WildPig2077/physical-ai26-course-project/issues/3)、[雙相機時序（#17）](https://github.com/WildPig2077/physical-ai26-course-project/issues/17)、[重設與移動的後牆接觸（#19）](https://github.com/WildPig2077/physical-ai26-course-project/issues/19)、[示範與 Rollout 的控制參數（#6）](https://github.com/WildPig2077/physical-ai26-course-project/issues/6)、[入盒判定（#2）](https://github.com/WildPig2077/physical-ai26-course-project/issues/2)及 Recorder 保存結果。若抓取依賴不存在的支撐面，即使成功率較高也要修正並重測。
2. **先交一小批。** 組員提供可回讀的成功示範與失敗紀錄。IL 端依[工程對齊 C 節](docs/entry-level/engineering-alignment.md)檢查八維回讀重播，再試跑短訓練與 Rollout。無法重現的示範只供診斷。
3. **驗收後再大量蒐集。** 預先切分訓練、開發與保留測試情境。[逐次記錄（#18）](https://github.com/WildPig2077/physical-ai26-course-project/issues/18) reset 與首筆有效影格的局部 XY、成功判定、保存索引、是否採用及失敗原因。[檢查位置覆蓋（#4）](https://github.com/WildPig2077/physical-ai26-course-project/issues/4)時，分開統計各顆格數與綠、藍、紅的聯合格號。補採後再次排查保留區與保留排列洩漏。
4. **分開比較三個問題。** 依[實驗流程第 4–5 節](docs/entry-level/experiment-protocol.md)比較教師改進前後、固定資料的學生改進前後、定版教師與學生的差距。擴區及等量補採為選做，僅用訓練和開發結果調整方案。
5. **保留官方基準。** 維持[公開評測程式](eval/toy_blocks_collection_eval.py)與共用 USD 原版，物理修正使用獨立配置。分開回報公開評測成績、自主測試與示範釋放後的穩定入盒結果。列出成功數、有效回合數、中止數及各項分母。
