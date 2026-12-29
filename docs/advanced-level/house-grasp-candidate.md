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

### 新模型的第一輪物理回查

使用 #78 的七筆示範新 v4，在 Windows 原生環境對跑 9322 第 68–71 題。
對照與原候選皆為成屋 3/4、撤手承重 3/4；第 70 題對照拒絕抓取，候選執行後失敗。
原先成功的三題未退步，前三對前 440 步命令與物理紀錄一致，第 71 題起步不同。
這是已曝光的定向開發題，不是新泛化率。

第 70 題候選最高只抬升 6.2722 mm，左右指最後觸頂為第 698、702 步，
第 713–1,080 步兩指互碰，共 368 步。末段不符合承重幾何，並非只因速度逾時。
原候選來源已保留在 `9059cf1` 與 `.worktree/advanced-grasp-v1`，失敗封包保留，不能採為成功示範。

### 獨立高度試驗

新增預設關閉的 `--ridge-extra-drop-mm`（0、2、4 mm），僅在原候選已選出第一個合格降爪點後，
固定其沿脊偏移、腕姿與閉爪時序，再將抓取和放置的手掌高度一起降低 2 mm。
重新檢查完整規劃、速限、腕姿、夾爪波形及橋／屋頂／桌面淨空，不合格即保留拒絕，
不另換沿脊點。權重與物理設定維持原樣。

以失敗回合第 440 步的同一影像與關節狀態離線計算，沿脊仍 −19.5 mm、
閉爪起點仍第 211 列；總降爪由 1.5 增為 3.5 mm，名義橋／屋頂／桌面間隙為
5.6293／8.8071／12.3603 mm，均通過原檢查。這些是計畫預估，不是物理成績。
執行與稽核兩端都須明確指定同一 `--ridge-extra-drop-mm`，並核對 trial、summary 與逐題紀錄。

額外 2 mm 的單跑仍未成屋，但最高抬升已達 176.9801 mm，左右指接觸延續至
第 1,082、1,080 步，沒有兩指互碰。屋頂在開爪前接近直立，開爪後橫向移出橋面並側倒，
因此不能當成成功示範或只有速度問題。來源 `6e6bb25` 與完整失敗封包均保留。

下一檔額外 4 mm 仍固定沿脊 −19.5 mm 與第 211 列閉爪，總降爪 5.5 mm。
同一輸入的名義橋／屋頂／桌面間隙為 5.5502／8.8071／10.3603 mm，通過原門檻；
這是計畫預估，物理成績尚未驗證。單變因與紀錄一致性測試連同既有抓取、模型、逐題稽核共
270 項通過。

新資料重建分支已凍結新 v4（雜湊開頭 `8437a65b151e`），正在執行固定開發評測。
本候選已套用該分支 `53f169c`、`54cf223` 的權重接線：執行與稽核兩端明確指定
`--model-sha256`，並驗證 775 列與 215／640 閉放爪時序；未指定仍要求歷史權重。
在原 200 項測試之外加入 17 項新權重與時序測試，整組 217 項通過。

接著在相同批次、
順序與種子下對跑原控制器和此候選。分列提前碰頂、雙指夾持、抬升碰橋、末段承重、
原速度判定與退步題。新權重的結果不得回填原 96 題歷史主表。
