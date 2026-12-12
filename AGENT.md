# Physical AI 小組協作指南

本專案的 Entry Level 要透過示範資料、模仿學習、資料驗證與 rollout 評估，找出失敗原因並比較改善前後的結果。課程要求以作業 PDF 與校方公告為準。組內溝通使用臺灣繁體中文，正式報告與簡報使用英文。

## 開始工作

1. 在 Repo 根目錄查 `git status -sb`、`git remote -v`、`git submodule status`。確認遠端是小組 Repo。可連線時優先用 `gh pr list`、`gh issue list` 與 `git fetch origin` 了解進度。無法同步時註明本機版本。
2. 先向委託者說明工作範圍、涉及檔案、驗證方式與是否消耗額度。尚未選題時，把文件中的疊杯、模型、分工和參數當作範例。先查既有工具是否足夠，再決定是否新增程式。
3. 以獨立分支處理單一工作，保留其他組員的修改。不要重設分支、覆寫共用成果或直接推送到課程上游。只在委託範圍內推送、建立 PR 或發送通知。建立 PR 不等於合併。
4. 不變更共用密碼。不要把帳密、金鑰、Token、SSH 連線資訊或含敏感資訊的截圖寫進版本庫、日誌或 PR。使用雲端前先確認授權範圍、使用時段與負責釋放的人，詳見 [GlowsAI 操作建議](docs/GlowsAI操作建議.md)。

## 按工作選擇環境

| 工作 | 入口 | 驗證重點 |
|---|---|---|
| 安裝與環境 | [Getting Started](docs/getting_started.md)、[Makefile](Makefile) | Linux、Python 3.11、uv、ffmpeg。依 Repo 鎖定的版本初始化 IsaacLab 子模組，避免自行更新至上游最新版。 |
| 模擬與蒐集 | [資料蒐集](docs/data_collection.md)、`packages/simulator/`、`scripts/datagen/generate.py`、`scripts/teleop.py` | 用模擬環境或 Isaac Lab 容器。分別記錄嘗試數、成功數及實際保存數。 |
| 資料驗證 | [驗證流程](docs/data_verification.md)、`scripts/store.py`、`packages/data_verification/` | 使用一般環境。複製 `specs/` 範本後填寫需求並說明依據。保留 verify 的覆蓋圖與 compare 的分布內外結果。 |
| 訓練與評估 | [LeRobot 訓練](docs/lerobot_training.md)、[Rollout](docs/rollout.md) | 一般環境訓練，模擬環境評估。保留官方 `eval/` 設定；自訂實驗另外命名。正式比較使用相同評估條件和正數 `--eval_rounds`。 |

## 驗證與交接

- 文件修改檢查相對連結、指令、敏感資料與 `git diff --cached --check`。只加入本次相關檔案。
- 程式修改按影響範圍測試。在已備妥相依套件的 Linux 主機執行 `make install-dev`、`make test`。Makefile 只選部分測試，其他測試可用 `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 uv run --extra dev pytest tests/test_figures.py` 等指令個別執行。單元測試無法證明模擬器能執行。
- 檢查資料集、權重、驗證資料庫、影片與輸出未被加入 Git。經授權後將資料集與最佳權重放到 Hugging Face，記錄版本。保留 Git SHA、任務、seed、資料版本、模型設定、成功判準、成功數與總次數。
- 每階段回報完成事項、測試與未測項目、費用、待決事項和下一步。清楚區分設定推算、合成資料結果與實機量測。使用雲端後確認成果已備份，交接時明列主機狀態。
