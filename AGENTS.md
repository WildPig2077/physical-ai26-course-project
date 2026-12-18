# Physical AI 小組協作

## 本組開發與協作規則

以下是小組的工作方式。撰寫文件、Issue 或 PR 時，針對每個項目說明**課程要求或官方預設**、**本組要做的事**及**驗證方式**。附上課程章節或程式路徑。表頭標明數值來源、單位和可否調整。由本組計算的結果要交代公式與分母，提案、範例、待定值及實測結果分開標示。

- 開始前用 `git status -sb` 確認分支與本機修改，優先透過 GitHub CLI 查看相關 PR 和 Issue。先同步工作範圍與驗證方式，保留其他組員的變更。
- 新工作從最新的 `origin/main` 開獨立分支，透過 PR 送審。只提交本次需要的檔案，不提交帳密、金鑰、資料集或模型權重，不變更共用密碼。
- **本機優先。** 開發、資料前處理、驗證、測試與小規模實驗盡量在本機完成。依[專案說明](docs/getting_started.md)選擇環境，資料檢視、驗證與訓練用一般環境，錄製、物理測試與 Rollout 用模擬器環境。
- 只有需要大量 GPU 運算或顯存時，才依 [GlowsAI 操作建議](docs/GlowsAI操作建議.md)使用雲端。開機前確認預估用量與釋放負責人，結束後核對備份、主機釋放狀態及實際扣點。
- 每階段用臺灣繁體中文回報變更、驗證結果、未驗證項目與下一步。區分程式預設、實驗提案與實測結果。雲端實驗另附版本、設定及實際扣點。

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

**本組決議與待定事項。** [#5](https://github.com/WildPig2077/physical-ai26-course-project/issues/5) 追蹤初始 XY 泛化。自主實驗固定起始高度、朝向、尺寸、外觀與盒子位置，控制光照和指令分布。正式錄製區、驗證區、網格、最低筆數、模型與預算待定。3 × 3 格、每格五筆是試算範例。四組對照實驗是本組提案。

修改生成位置請看[錄製指南](docs/data_collection.md)，修改覆蓋要求請看[位置驗證指南](docs/object_pose.md)。[公開 Rollout](docs/rollout.md) 另讀評測檔。錄製與驗證設定不會改變公開初始位置。私有評測使用不同位置，勿把公開區當成私有範圍。

### 本組文件索引

以下是組員整理的操作說明。遇到數值或要求不一致時，先對照課程原文和對應版本的程式。優先讀取工作分支內的同名文件。下表四份工程文件固定在 PR #8 的 `d3a5d3a`，控制方式固定在 PR #9 的 `2d4ad19`。若本機缺少文件或版本不同，請查閱 [PR #8 工程文件最新修訂](https://github.com/WildPig2077/physical-ai26-course-project/pull/8/files) 與 [PR #9 控制方式](https://github.com/WildPig2077/physical-ai26-course-project/pull/9/files)。

| 工作 | 參考文件 | 查閱重點 |
|---|---|---|
| 第一次接手任務 | [完整實作流程](docs/entry-level/toy-blocks-implementation-guide.html) | 示範蒐集、資料驗證、模型訓練、評測迭代與課程交付要求 |
| 檢查場景與物件 | [環境與場景說明](docs/entry-level/toy-blocks-environment.html) | 相機、物件配置、碰撞幾何與入盒判定 |
| 查官方泛化方法 | [三軸泛化方法比較](docs/entry-level/toy-blocks-generalization-methods.html) | 本組採用 Object Poses，其他兩軸供查閱 |
| 分工、測試與送審 | [開發與協作流程](https://github.com/WildPig2077/physical-ai26-course-project/blob/d3a5d3a2030accafc09daeca8130c5f83c4a8e2f/docs/entry-level/development-workflow.md) | 各類修改的最小測試與 PR 交付內容 |
| 正式蒐集前驗收 | [工程對齊規格](https://github.com/WildPig2077/physical-ai26-course-project/blob/d3a5d3a2030accafc09daeca8130c5f83c4a8e2f/docs/entry-level/engineering-alignment.md) | 物理、視覺、控制、入盒與資料完整性的驗收方法 |
| 設計實驗與解讀結果 | [實驗設計與驗證流程](https://github.com/WildPig2077/physical-ai26-course-project/blob/d3a5d3a2030accafc09daeca8130c5f83c4a8e2f/docs/entry-level/experiment-protocol.md) | XY 偏移換算、保留情境、擴區與等量補採對照、配對成功率 |
| 建立單次實驗紀錄 | [實驗紀錄範本](https://github.com/WildPig2077/physical-ai26-course-project/blob/d3a5d3a2030accafc09daeca8130c5f83c4a8e2f/docs/entry-level/experiment-log-template.md) | 複製到 `outputs/experiments/<RUN_ID>/log.md`，保留原範本 |
| 查控制方式與動作欄位 | [機械手臂控制方式](https://github.com/WildPig2077/physical-ai26-course-project/blob/2d4ad19ac9708a6b077d07876e009a45369582db/docs/robot-arm-control.md) | 關節與末端控制、絕對目標、相對增量及殘差修正 |

### 本組正式蒐集前的檢查與實驗提案

1. **先做小批次診斷。** 核對[碰撞與實際支撐面（#3）](https://github.com/WildPig2077/physical-ai26-course-project/issues/3)、雙相機影像與動作時序、[示範與 Rollout 的控制參數（#6）](https://github.com/WildPig2077/physical-ai26-course-project/issues/6)、[入盒判定（#2）](https://github.com/WildPig2077/physical-ai26-course-project/issues/2)及 Recorder 保存結果。若抓取依賴不存在的支撐面，即使成功率較高也要修正並重測。
2. **驗收後再大量蒐集。** 預先切分訓練、開發與保留測試情境。逐次記錄 reset 與首筆有效影格的局部 XY、成功判定、保存索引、是否採用及失敗原因。[檢查位置覆蓋（#4）](https://github.com/WildPig2077/physical-ai26-course-project/issues/4)時，分開統計各顆格數與綠、藍、紅的聯合格號。補採後再次排查保留區與保留排列洩漏。
3. **本組對照實驗提案。** 等量比較官方錄製範圍與本組擴大範圍。比較定向和隨機補採時，共用基礎資料、可取樣區、合格新增筆數和訓練預算。僅用訓練與開發結果決定補採，依實際初值、光照和指令配對自主測試。
4. **保留官方基準。** 維持[公開評測程式](eval/toy_blocks_collection_eval.py)與共用 USD 原版，物理修正使用獨立配置。分開回報公開評測成績、自主測試與示範釋放後的穩定入盒結果。列出成功數、有效回合數、中止數及各項分母。
