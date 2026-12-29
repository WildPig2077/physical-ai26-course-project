# 抓取候選｜將既有定向試驗整理成可驗證分支

[原試驗與限制](house-bridge-search.md) · [交接](../../HANDOFF.md)

## 依據與本組工作

課程 §2.2、§6.4 要求評估自訂任務與改進。本分支從 `77dfe82` 開始，
依序套用 Git 內既有的 `bridge-search.patch`、`ridge-lower.patch`、
`ridge-preclose.patch`，整理為直接可執行的候選，不新增實驗成績。

三份差異檔來自已看過開發失敗後的定向試驗。歷史結果與限制以原試驗頁為準。
候選不是新的通用抓取演算法，尚未驗證本次新模型的物理表現。

## 行為與控制變因

- `refine=False` 保持原規劃行為。啟用既有 refined handoff 後，只有原本唯一拒絕原因為
  `approach_bridge_gap`、物件可觀測且原腕姿分支存在時，才繼續原候選搜尋。
- 原 64 組搜尋仍全部失敗時，才試沿脊 18.5、19.0、19.5 mm 與下降 0.5、1.0、1.5 mm。
  這些是既有實驗的固定候選值，單位 mm，不是實測間隙。
- 降爪候選通過原規劃、腕姿、速限與淨空檢查後，持續閉爪提前 4 步（60 Hz 下約 66.7 ms），
  再檢查接近間隙。未通過時維持拒絕。
- 權重、物理參數、成功判定與 1,200 步時限不在本分支變更範圍。

本分支沿用既有 `--refined-handoff` 開關啟用候選，沒有新增 CLI 開關。
做原版對照時須使用未套用差異檔的程式副本，不能在這個分支用同一開關假裝執行舊版。

## 2026-12-30 離線驗證

在本候選 worktree 使用主工作目錄 `.venv`，停用 pytest 外掛自動載入與快取。
以下兩組檔案互不重複，合計 200 項通過；此數字是測試數，不是模擬回合數。

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 <project>/.venv/bin/python -m pytest -q -p no:cacheprovider \
  tests/test_house_ridge_lower.py tests/test_house_ridge_preclose.py \
  tests/test_house_bridge_search.py tests/test_house_grasp_dwell.py \
  tests/test_house_grasp_guard.py tests/test_house_refined_handoff.py tests/test_house_early_contacts.py
# 109 passed

PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 <project>/.venv/bin/python -m pytest -q -p no:cacheprovider \
  tests/test_house_yaw_commands.py tests/test_house_xy_yaw_ik.py \
  tests/test_house_righting_contacts.py tests/test_house_place_guards.py
# 91 passed
```

## 下一步

新資料重建分支已凍結新 v4（雜湊開頭 `8437a65b151e`），正在執行固定開發評測。
本候選已套用該分支 `53f169c`、`54cf223` 的權重接線：執行與稽核兩端明確指定
`--model-sha256`，並驗證 775 列與 215／640 閉放爪時序；未指定仍要求歷史權重。
在原 200 項測試之外加入 17 項新權重與時序測試，整組 217 項通過。

接著在相同批次、
順序與種子下對跑原控制器和此候選。分列提前碰頂、雙指夾持、抬升碰橋、末段承重、
原速度判定與退步題。新權重的結果不得回填原 96 題歷史主表。
