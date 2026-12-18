# Physical AI 小組協作

## 開發與協作

- 開始前用 `git status -sb` 確認分支與本機修改，優先透過 GitHub CLI 查看相關 PR 和 Issue。先同步工作範圍與驗證方式，保留其他組員的變更。
- 新工作從最新的 `origin/main` 開獨立分支，透過 PR 送審。只提交本次需要的檔案，不提交帳密、金鑰、資料集或模型權重，不變更共用密碼。
- **本機優先。** 開發、資料前處理、驗證、測試與小規模實驗盡量在本機完成。依[專案說明](docs/getting_started.md)選擇環境，資料檢視、驗證與訓練用一般環境，錄製、物理測試與 Rollout 用模擬器環境。
- 只有需要大量 GPU 運算或顯存時，才依 [GlowsAI 操作建議](docs/GlowsAI操作建議.md)使用雲端。開機前確認預估用量與釋放負責人，結束後核對備份、主機釋放狀態及實際扣點。
- 每階段用臺灣繁體中文回報變更、驗證結果、未驗證項目與下一步。區分程式預設、實驗提案與實測結果。雲端實驗另附版本、設定及實際扣點。

## Entry Level｜積木入盒（Toy Blocks Collection）

課程要求至少驗證一個官方泛化軸並說明設定依據。依[小組決議（#5）](https://github.com/WildPig2077/physical-ai26-course-project/issues/5)，先驗證積木初始位置，再評估光照強度與色溫。名稱與顏色指稱視模型及資源決定，只改任務文字。初始旋轉、尺寸及實際換色留作延伸研究。

### 依工作查閱文件

優先讀取工作分支內的同名文件。若本機缺少 Markdown，下表連結可直接查閱 [PR #8](https://github.com/WildPig2077/physical-ai26-course-project/pull/8) 與 [PR #9](https://github.com/WildPig2077/physical-ai26-course-project/pull/9) 的送審版本。

| 工作 | 參考文件 | 查閱重點 |
|---|---|---|
| 第一次接手任務 | [完整實作流程](docs/entry-level/toy-blocks-implementation-guide.html) | 示範蒐集、資料驗證、模型訓練、評測迭代與課程交付要求 |
| 檢查場景與物件 | [環境與場景說明](docs/entry-level/toy-blocks-environment.html) | 相機、物件配置、碰撞幾何與入盒判定 |
| 選擇泛化方法 | [三軸泛化方法比較](docs/entry-level/toy-blocks-generalization-methods.html) | 各軸的取樣策略、設定範例與驗證證據 |
| 分工、測試與送審 | [開發與協作流程](https://github.com/WildPig2077/physical-ai26-course-project/blob/e4b21d71758cd8f27254aae0d68c3f2c4a853695/docs/entry-level/development-workflow.md) | 各類修改的最小測試與 PR 交付內容 |
| 正式蒐集前驗收 | [工程對齊規格](https://github.com/WildPig2077/physical-ai26-course-project/blob/e4b21d71758cd8f27254aae0d68c3f2c4a853695/docs/entry-level/engineering-alignment.md) | 物理、視覺、控制、入盒與資料完整性的驗收方法 |
| 設計實驗與解讀結果 | [實驗設計與驗證流程](https://github.com/WildPig2077/physical-ai26-course-project/blob/e4b21d71758cd8f27254aae0d68c3f2c4a853695/docs/entry-level/experiment-protocol.md) | 情境切分、位置網格、等量補蒐對照與成功率分母 |
| 建立單次實驗紀錄 | [實驗紀錄範本](https://github.com/WildPig2077/physical-ai26-course-project/blob/e4b21d71758cd8f27254aae0d68c3f2c4a853695/docs/entry-level/experiment-log-template.md) | 複製到 `outputs/experiments/<RUN_ID>/log.md`，保留原範本 |
| 查控制方式與動作欄位 | [機械手臂控制方式](https://github.com/WildPig2077/physical-ai26-course-project/blob/2d4ad19ac9708a6b077d07876e009a45369582db/docs/robot-arm-control.md) | 關節與末端控制、絕對目標、相對增量及殘差修正 |

### 正式蒐集與評測

1. **先做小批次診斷。** 核對[碰撞與實際支撐面（#3）](https://github.com/WildPig2077/physical-ai26-course-project/issues/3)、雙相機影像與動作時序、[示範與 Rollout 的控制參數（#6）](https://github.com/WildPig2077/physical-ai26-course-project/issues/6)、[入盒判定（#2）](https://github.com/WildPig2077/physical-ai26-course-project/issues/2)及 Recorder 保存結果。若抓取依賴不存在的支撐面，即使成功率較高也要修正並重測。
2. **驗收後再大量蒐集。** 事先切分訓練、開發與保留測試情境。逐區記錄嘗試、成功、失敗、保存數與失敗原因。[檢查位置覆蓋（#4）](https://github.com/WildPig2077/physical-ai26-course-project/issues/4)時，分開統計單顆積木的起始位置與三顆積木的聯合排列。換 seed 無法保證產生未見條件。
3. **保留官方基準。** 維持[公開評測程式](eval/toy_blocks_collection_eval.py)與共用 USD 原版，物理修正使用獨立配置。分開回報官方成績、自主測試與示範釋放後的穩定入盒結果。列出成功數、有效回合數、中止數及各項分母。
