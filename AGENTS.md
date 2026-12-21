# Physical AI 小組協作

- 開始前用 `git status -sb` 確認分支與本機修改，優先透過 GitHub CLI 查看相關 PR 和 Issue。先同步工作範圍與驗證方式，保留其他組員的變更。
- **本機優先。** 開發、資料前處理、驗證、測試與小規模實驗盡量在本機完成。只有需要大量 GPU 運算或顯存時，才依 [GlowsAI 操作建議](docs/GlowsAI操作建議.md) 使用雲端。開機前確認預估用量與釋放負責人，結束後核對備份與主機狀態。
- 使用獨立分支與 PR。只提交本次工作需要的檔案，不提交帳密、金鑰、資料集或模型權重，不變更共用密碼。
- 依 [專案說明](docs/getting_started.md) 選擇環境。每階段用臺灣繁體中文回報變更、驗證結果、未驗證項目與下一步。雲端實驗另附版本、設定及實際扣點。
- 請不要主動發PR到 `main`，也不要直接在 `main` 上修改。若想要做PR或在 `main` 上修改，請先詢問過使用者或專案負責人，並在 PR 中說明修改內容與原因。
## Entry level

目前以「積木入盒（Toy Blocks Collection）」為實作任務，相關文件如下：

- [完整實作流程](docs/entry-level/toy-blocks-implementation-guide.html)：任務定義、資料蒐集、資料驗證、模型架構、訓練、評估迭代與課程交付要求。
- [環境與場景說明](docs/entry-level/toy-blocks-environment.html)：積木入盒的模擬環境與場景配置。
- [三軸泛化方法比較](docs/entry-level/toy-blocks-generalization-methods.html)：物件位置、光照、物件指稱各三種實作方法，包含設定範例、優缺點與驗證方式。
