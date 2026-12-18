# 積木入盒｜開發與協作流程

從 [小組協作原則](../../AGENTS.md) 到一次可重現的修改。先確認問題與負責範圍，從最新主線開分支，做能區分修改前後的最小測試，再交給另一位組員檢查。

[工程對齊規格](engineering-alignment.md) · [實驗與驗證](experiment-protocol.md) · [實驗紀錄範本](experiment-log-template.md)

## 1　接手前確認範圍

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

## 2　先決定要保留什麼證據

| 工作 | 最小可檢查單位 | 交付給審查者 |
|---|---|---|
| [#2 入盒判定](https://github.com/WildPig2077/physical-ai26-course-project/issues/2) | 同一幀、相同盒子姿態，重算新舊判定 | 邊界回歸測試、誤收與漏收案例、逐環境結果 |
| [#3 碰撞](https://github.com/WildPig2077/physical-ai26-course-project/issues/3) | 同一起始狀態與夾爪路徑，對照凹槽及實體面 | 資產版本、疊圖、接觸及支撐證據 |
| [#6 阻尼](https://github.com/WildPig2077/physical-ai26-course-project/issues/6) | 同一段命令，分別做空載及帶物重播 | 實際參數、首次偏離步數、關節與指距曲線 |
| [#4 初始位置](https://github.com/WildPig2077/physical-ai26-course-project/issues/4) | 對照設定範圍、實際生成、成功保存及評測初值 | 各顆積木的網格統計、失敗集中區與補採依據 |
| [#5 泛化實驗](https://github.com/WildPig2077/physical-ai26-course-project/issues/5) | 固定其他條件，比較兩組同等資料量的實驗 | 資料版本、規格、模型、評測日誌、分母及限制 |
| 文件 | 逐條核對程式與引用來源 | 相對連結、指令適用環境、已測與未測範圍 |

先保留能重現問題的輸入與原始輸出，再修正並重跑相同輸入。無法固定場景時記錄實際差異。對照結果若同時改了碰撞體、阻尼與資料量，就不能把改善歸因於其中一項。

## 3　選擇環境與測試

以[環境安裝說明](../getting_started.md)和 [Makefile](../../Makefile) 為準。以下為 Linux 主機指令。先確認 `uv`、`make`、`ffmpeg` 與子模組可用。安裝目標會同步環境和子模組，已有可用環境時直接跑對應測試。

| 要做的事 | 環境與入口 | 驗證範圍 |
|---|---|---|
| 本機開發與離線測試 | `make install-dev`，再 `make test` | Makefile 列出的六個測試檔，包含指令接線、覆蓋率及資料緩衝等 |
| 資料檢視、驗證與訓練 | 一般環境 `.venv`，以 `make install-gen` 安裝、`make launch-gen` 進入 | LeRobot 資料、規格驗證、訓練設定及輸出 |
| 接觸、重播、錄製與 Rollout | 支援 Isaac Sim 的主機，以 `make install-sim` 安裝、`make launch-sim` 進入 `.venv-sim` | 模擬器實際載入的場景、參數及執行結果 |

變更圖表或文字報表時可在開發環境加跑下列測試。新寫的測試若未列入 `make test`，也要另行執行並附指令。

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 uv run --extra dev pytest \
  tests/test_figures.py tests/test_render.py
```

**本機優先。** 純文件工作可在本機查來源、連結及範例。涉及物理或影像的改動，先跑小批次並填[驗收總表](engineering-alignment.md#驗收總表)，清楚標記仍待模擬器驗證的項目。正式蒐集與對照設計見[實驗流程](experiment-protocol.md)。

需要雲端 GPU 時依 [GlowsAI 操作建議](../GlowsAI操作建議.md) 確認機型、每小時費率、預估時間、可用額度與釋放負責人。收工時先驗證持久儲存的備份可讀，確認其他人已停用該機，再執行 Stop & Release，核對 `Terminated`、實際扣點及結束時間。

## 4　交付與回復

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

### PR 說明範本

```markdown
## 問題與變動
- 關聯 Issue、重現方式與修改前行為
- 修改範圍、修改後預期與刻意保留的行為

## 驗證
- 分支基準、測試環境、可重跑指令
- 修改前後結果與證據位置
- 尚未驗證的項目、原因與風險

## 影響與交接
- 受影響的資料集、模型與相依 PR
- 回復方法、需重跑的驗收項目、下一位接手者
```

審查時以實際差異及可重現結果為準。遇到衝突先保留雙方意圖，整合後重跑受影響測試。若改動使舊資料失效，隔離該批次、保留原始紀錄，切回已知可用的程式與資產組合確認問題，另提修正或回復 PR。
