# 積木入盒｜開發與協作流程

**課程要求**決定評測與報告要交哪些證據。**本組工作流程**規定如何分支、分工、驗收與送審，依[小組協作原則](../../AGENTS.md)執行。以下 Git 指令、Issue 編號及 PR 檢查清單供本組協作。

[工程對齊規格](engineering-alignment.md) · [實驗與驗證](experiment-protocol.md) · [實驗紀錄範本](experiment-log-template.md)

## 課程要什麼，本組怎麼做

作業章節指課程文件《Robot Learning from Evaluation Feedback》。下表右欄列出本組的分工與交付方式。

| 階段 | 官方要求或提供的工具 | 本組分工與交接 |
|---|---|---|
| 蒐集（作業 §2.1、§5.4） | 選定一項任務，用 LeRobot Recorder 蒐集並檢視示範。可調整錄製設定 | 本組選積木入盒。錄製端對照[官方預設](../data_collection.md)，記錄每顆的起始位置、調整理由及資料版本 |
| 驗證（§3.5、§5.5） | 至少驗證一個泛化軸。各組自訂規格並說明依據 | 資料端用 [Object Poses](../object_pose.md) 檢查三顆各自的 XY，另做聯合排列、保留情境與失敗追蹤 |
| 訓練與評測（§5.6–5.8） | 訓練並評測策略，公開積木任務限時 60 秒，三顆同時入盒達標 | 訓練端交付模型、超參數及曲線。評測端保留[公開評測](../../eval/toy_blocks_collection_eval.py)原始成績，另測未見情境和放手後穩定性 |
| 分析（§6.1、§6.4） | 用覆蓋圖、覆蓋內外成功率及改進前後結果支持分析 | 先核對資料與日誌。擴區、等量補採和配對比較是本組實驗提案，依小批結果決定規模 |

**修改前先確認檔案的用途。** 錄製任務的 `init_state.pos` 和 `pose_ranges` 會改變示範取樣。`object_pose.ttl` 副本只改驗證要求。公開評測另讀 `eval/`，本組的物理及取樣變體使用獨立設定。三類改動各自附上來源、原值、新值及預期影響。

## 1　本組接手前確認範圍

以下 Bash 指令從 Git 專案根目錄執行。先確認 `origin` 指向小組專案，查看已有人在做的修改。沒有安裝 GitHub CLI 時可直接看 [Issues](https://github.com/WildPig2077/physical-ai26-course-project/issues) 和 [Pull requests](https://github.com/WildPig2077/physical-ai26-course-project/pulls)。

```bash
git status -sb
git remote -v
git submodule status --recursive
gh issue list --state open
gh pr list --state open
```

- **有未完成的修改時**，先確認歸屬，保留原工作樹。需要並行開發時可用另一個 worktree。不要為了切換分支清掉他人的檔案。
- **分工看實際檔案**。例如 [#2](https://github.com/WildPig2077/physical-ai26-course-project/issues/2) 的判定與 [#6](https://github.com/WildPig2077/physical-ai26-course-project/issues/6) 的阻尼都會讀到同一份[狀態機](../../packages/simulator/src/simulator/datagen/state_machine/toy_blocks_collection.py)。先約定誰改哪個函式，分別保留前後測試，再驗證合併後的行為。
- **一個分支回答一個可驗證問題**。以下用入盒判定舉例。每次換成自己的新分支名。若名稱已存在，先查看原分支用途。

```bash
git fetch origin main:refs/remotes/origin/main
git switch --no-track -c fix/toy-blocks-in-box origin/main
git rev-parse HEAD origin/main
git status -sb
```

確認兩個提交雜湊相同。在切換前後如發現子模組有本地修改，先保留並確認來源。需要初始化時以 `git submodule update --init --recursive` 取主專案指定版本。重現實驗時避免用 `--remote` 追蹤子模組最新版本。

## 2　本組各項工程驗收與交付

下表是本組對程式與資產差異安排的測試。各項對應的官方程式現況、課程成功標準及小組品質判準見[工程對齊規格](engineering-alignment.md)。

| 本組工作 | 最小可檢查單位 | 交付給審查者 |
|---|---|---|
| [#2 入盒判定](https://github.com/WildPig2077/physical-ai26-course-project/issues/2) | 同一幀、相同盒子姿態，重算新舊判定 | 邊界回歸測試、誤收與漏收案例、逐環境結果 |
| [#3 碰撞](https://github.com/WildPig2077/physical-ai26-course-project/issues/3) | 同一起始狀態與夾爪路徑，對照凹槽及實體面 | 資產版本、疊圖、接觸及支撐證據 |
| [#6 阻尼](https://github.com/WildPig2077/physical-ai26-course-project/issues/6) | 同一段命令，分別做空載及帶物重播 | 實際參數、首次偏離步數、關節與指距曲線 |
| [#4 初始位置](https://github.com/WildPig2077/physical-ai26-course-project/issues/4) | 追一筆嘗試從目標 XY、reset、首幀到採用索引，再測一筆跨格或漏存 | 各顆網格、綠藍紅聯合頻數、保留清單交集及失敗階段 |
| [#5 位置泛化](https://github.com/WildPig2077/physical-ai26-course-project/issues/5) | 本組提議先固定資料量比較原錄製區及擴大區，再從同一批資料等量補採 | 規格、資料與模型版本、情境配對表、官方及自主成績、分母及限制 |
| 文件 | 標清課程要求、官方預設、本組換算、決議、提案和實測 | 相對連結、指令適用環境、已測與未測範圍 |

先保留能重現問題的輸入與原始輸出，再修正並重跑相同輸入。無法固定場景時記錄實際差異。對照結果若同時改了碰撞體、阻尼與資料量，就不能把改善歸因於其中一項。

**本組位置泛化的交接順序**

1. 資料端可先照[實驗流程](experiment-protocol.md)第 2 節跑離線分格例，測格線、越界，以及「單格都有資料、聯合排列從未出現」。同時進行碰撞、控制和入盒判定的診斷。
2. 錄製端以同一份情境清單跑單環境，再測兩個環境一成一敗。交付逐次紀錄、實際保存索引及一例跨格的追蹤結果。評測端用兩環境三回合核對末批與自動重設。
3. 工程驗收通過後，凍結工作區、可補格、開發及保留情境。用[紀錄範本](experiment-log-template.md)交付每組的資料清單、雜湊、驗證結果及原始日誌，讓另一位組員重算覆蓋與配對結果。

## 3　官方環境與本組測試

**官方提供的入口。** 以[環境安裝說明](../getting_started.md)和 [Makefile](../../Makefile) 為準。以下為 Linux 主機指令。先確認 `uv`、`make`、`ffmpeg` 與子模組可用。安裝目標會同步環境和子模組，已有可用環境時直接跑對應測試。

| 要做的事 | 環境與入口 | 驗證範圍 |
|---|---|---|
| 本機開發與離線測試 | `make install-dev`，再 `make test` | Makefile 列出的六個測試檔，包含指令接線、覆蓋率及資料緩衝等 |
| 資料檢視、驗證與訓練 | 一般環境 `.venv`，以 `make install-gen` 安裝、`make launch-gen` 進入 | LeRobot 資料、規格驗證、訓練設定及輸出 |
| 接觸、重播、錄製與 Rollout | 支援 Isaac Sim 的主機，以 `make install-sim` 安裝、`make launch-sim` 進入 `.venv-sim` | 模擬器實際載入的場景、參數及執行結果 |

**本組送審前的檢查。** 變更圖表或文字報表時可在開發環境加跑下列測試。新寫的測試若未列入 `make test`，也要另行執行並附指令。

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 uv run --extra dev pytest \
  tests/test_figures.py tests/test_render.py
```

**本機優先。** 純文件工作可在本機查來源、連結及範例。涉及物理或影像的改動，先跑小批次並填[驗收總表](engineering-alignment.md#驗收總表)，清楚標記仍待模擬器驗證的項目。正式蒐集與對照設計見[實驗流程](experiment-protocol.md)。

需要雲端 GPU 時依 [GlowsAI 操作建議](../GlowsAI操作建議.md) 確認機型、每小時費率、預估時間、可用額度與釋放負責人。收工時先驗證持久儲存的備份可讀，確認其他人已停用該機，再執行 Stop & Release，核對 `Terminated`、實際扣點及結束時間。

## 4　課程交付與本組送審

### 課程交付要求

以下依作業 §6.3–6.4、§7 整理。校方另行公告的期限、平台、簡報形式和排行榜安排由本組確認。

- **報告格式。** 單一英文 PDF，含參考文獻與附錄至多 15 頁。依序為 Task Description、Data Collection、Policy Training、Experimental Results、Discussion、Work Distribution、Resources。Entry Level 完成未標為 Advanced 的必要項目。
- **實驗證據。** 提供資料總回合數、各錄製方法占比、資料檢視圖、模型架構、訓練設定及損失曲線。說明規格選值、達標與未達項目、覆蓋圖、覆蓋內外成功率及下一輪改動。列出 Rollout 回合數、成功條件、成功率及截圖，保留前後比較。
- **分工與資源。** 列出每人職責和貢獻比例，合計 100%。附可公開存取的 Hugging Face 資料集、最佳 checkpoint 與 GitHub 專案連結。Git 不收錄金鑰、資料集或權重。
- **繳交。** `<group-id>_cp.zip` 根目錄放 `report.pdf`，校方要求影片時再放 `video.mp4`，不多包一層目錄。如需簡報，使用英文，總長最多 15 分鐘。

### 本組 Git 與實驗產物管理

- **版本控制**包含本次必要的程式、測試、文件及可公開的設定。評測原檔和共用 USD 保留原版。實驗變體使用獨立路徑，清楚標示作用範圍。
- **實驗產物**放在 `datasets/`、`stores/`、`checkpoints/` 或 `outputs/` 等忽略目錄。忽略目錄不提供備份。另存可供組員存取的版本、雜湊與檔案位置。勿提交原始資料、權重、金鑰、存取權杖或含密碼的輸出。
- **送審前**查看所有新檔及差異。`git diff` 不顯示未追蹤檔案，需直接開啟檢查。準備提交時只加入本次明確選定的路徑，再看暫存區。

```bash
git status --short --untracked-files=all
git diff --check
git diff
# 選定檔案並加入暫存區後
git diff --cached --check
git diff --cached
```

### 本組 PR 說明範本

```markdown
## 依據與本組改動
- 關聯 Issue、課程要求或官方程式預設、來源章節與檔案位置
- 本組問題、重現方式、修改前後差異與預期改善
- 說明影響錄製、驗證或自主評測的哪一端，公開評測如何保持原樣

## 驗證
- 分支基準、測試環境、可重跑指令
- 修改前後結果與證據位置
- 尚未驗證的項目、原因與風險

## 影響與交接
- 受影響的資料集、模型與相依 PR
- 回復方法、需重跑的驗收項目、下一位接手者
```

審查時以實際差異及可重現結果為準。遇到衝突先保留雙方意圖，整合後重跑受影響測試。若改動使舊資料失效，隔離該批次、保留原始紀錄，切回已知可用的程式與資產組合確認問題，另提修正或回復 PR。
