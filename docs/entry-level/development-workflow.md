# 積木入盒｜開發與協作流程

**課程要求**決定評測與報告要交哪些證據。**本組工作流程**規定如何分支、分工、驗收與送審，依[小組協作原則](../../AGENTS.md)執行。以下 Git 指令、Issue 編號及 PR 檢查清單供本組協作。

[工程對齊規格](engineering-alignment.md) · [實驗與驗證](experiment-protocol.md) · [實驗紀錄範本](experiment-log-template.md)

## 課程要什麼，本組怎麼做

作業章節指課程文件《Robot Learning from Evaluation Feedback》。下表右欄列出本組的分工與交付方式。

| 階段 | 官方要求或提供的工具 | 本組分工與交接 |
|---|---|---|
| 蒐集（作業 §2.1、§5.4） | 選定一項任務，用 LeRobot Recorder 蒐集並檢視示範。可調整錄製設定 | 本組選積木入盒。錄製端對照[官方預設](../data_collection.md)，記錄每顆的起始位置、調整理由及資料版本 |
| 驗證（§3.5、§5.5） | 至少驗證一個泛化軸。各組自訂規格並說明依據 | 資料端用 [Object Poses](../object_pose.md) 檢查三顆各自的 XY，另查[收納盒與聯合排列](split-contract.md#盒位分組與隔離)、保留情境和失敗紀錄 |
| 訓練與評測（§5.6–5.8） | 訓練並評測策略，公開積木任務限時 60 秒，三顆同時入盒達標 | 訓練端交付模型、超參數及曲線。評測端保留[公開評測](../../eval/toy_blocks_collection_eval.py)原始成績，另測未見情境和放手後穩定性 |
| 分析（§6.1、§6.4） | 用覆蓋圖、覆蓋內外成功率及改進前後結果支持分析 | 教師與 IL 學生各自比較改進前後，另在相同情境比較兩者的成功率、完成時間及流暢度。擴區與等量補採為選做 |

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
| [#4 教師與資料](https://github.com/WildPig2077/physical-ai26-course-project/issues/4) | 同一批開發情境試跑教師，追一筆嘗試從目標 XY、reset、首幀到採用索引 | 教師版本、三項表現、積木與盒位網格、三顆排列與四件組合頻數、保留清單交集及失敗階段 |
| [#23 純 IL](https://github.com/WildPig2077/physical-ai26-course-project/issues/23) | 小批載入與重播，短訓練後從 checkpoint 自主執行 | 資料與模型版本、訓練設定、曲線、公開及自主成績 |
| [#5 共同設計](https://github.com/WildPig2077/physical-ai26-course-project/issues/5) | 對回相同案例，重算成功率及雙方皆成功時的時間與流暢度差 | 情境配對表、有效回合數、缺測與無法配對的原因 |
| 文件 | 標清課程要求、官方預設、本組換算、決議、提案和實測 | 相對連結、指令適用環境、已測與未測範圍 |

先保留能重現問題的輸入與原始輸出，再修正並重跑相同輸入。無法固定場景時記錄實際差異。對照結果若同時改了碰撞體、阻尼與資料量，就不能把改善歸因於其中一項。

### 本組交接順序

**WildPig2077 負責教師與示範，KamiTing 負責工程對齊、IL 訓練與評測。** 雙方先在 #5 確認初始 XY 的訓練、開發與保留情境，依[實驗流程第 5 節](experiment-protocol.md)約定量測方法與容差。初期可並行測試取樣、教師控制和學生資料載入。

| 階段 | 交付與核對 | 有落差時怎麼處理 |
|---|---|---|
| 小批試交 | #4 給一段可回讀的成功示範、一筆失敗嘗試紀錄、初始條件及教師與控制版本。#23 核對雙視角、關節、任務文字與八維動作，試跑重播、短訓練與 Rollout | 回報案例、首次偏離步和原始紀錄。起點或動作重播有差異，先查時序與控制。流程試跑不作為模型成績 |
| 正式交付 | #4 附教師重跑方法、各版本表現、LeRobot v3 資料版本、切分清單及雜湊、覆蓋圖、未達格、嘗試與保存對照、失敗摘要和重播證據 | #23 回讀並重算。索引對不上、保留情境洩漏或無法重播時，隔離受影響資料，修正後給新版本與差異 |
| 評測回交 | #23 交付訓練指令、選模依據、權重位置及逐回合結果。雙方用[實驗紀錄](experiment-log-template.md)複核指標和失敗片段 | 若教師也失敗，回查操作與場景。若教師成功而學生失敗，先查八維重播，再查模型。只用開發案例決定下一輪改動 |

**小批驗收。** 資料端先用[實驗流程第 2 節](experiment-protocol.md)檢查格線、越界及未見排列，再用同一份情境清單測單環境、雙環境一成一敗及沉降跨格。評測端用兩環境三回合檢查末批及自動重設。通過後固定整合版本和切分，再大量錄製。#4 的交付以資料可追查與重播為準，學生最後成績由 #23 回報。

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
