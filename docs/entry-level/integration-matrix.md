# 積木入盒｜PR 整合矩陣與回歸清單（T002）

**結論**：目標五個 PR（#12、#15、#16、#20、#24）**皆已合併進入 `origin/main` 與查核時的分支 `docs/il-readiness`（HEAD `16aa6cc`）**。五筆合併提交各自經 `git show --remerge-diff --stat` 查核均無差異；官方[公開評測](../../eval/toy_blocks_collection_eval.py)與四份原始物件 USD 資產相對上游基準 `e7cc95b` 零差異。2026-12-22 複驗已於 `il-readiness`（`16aa6cc`）通過 #12、#15、#16 三支離線 `pytest`；模擬器側整合驗證尚未於 `16aa6cc` 執行。本文件僅作整合盤點與回歸索引，不新增驗收門檻，也不執行合併、切分支、環境變更或分支清理；合併操作另依[開發與協作流程](development-workflow.md)處理。

**範圍與基線**：對應 [tasks.md](tasks.md) 之 T002、[個人分工](progress/physical-ai-tasks-kamiting.md)與 [AGENTS.md](../../AGENTS.md)，參照課程作業 §2.1、§5.3–5.8。查核基線為 `docs/il-readiness`＝`origin/main`＝`16aa6cc`、課程上游基準 `e7cc95b`／`08b71f8`、五個 PR 共同分出點 `8d35ebf`、鎖定子模組 `dependencies/IsaacLab`＝`4df6560`。（鄰近合併之 PR #21 `f519aa9`、#25 `b744df4`、#26 `16aa6cc` 亦已在分支上；[tasks.md](tasks.md) 起草於五個 PR 仍 OPEN 之際，以下路徑保留當時的版本，圖檔連結指向現行位置。）

---

## 整合後複核（2026-12-28）

以下採 [main 3aa7b9e](https://github.com/WildPig2077/physical-ai26-course-project/commit/3aa7b9ebb6affdefb9faf2a10d2a9df338c82a76)，保留下方 T002 原始盤點的版本與結果。模擬資料來自 12 月 27 日，28 日重跑離線測試並回讀紀錄。

| 細項與已合併 PR | 本組驗收結果 | 重跑入口與界線 |
|---|---|---|
| T015 · [PR #12](https://github.com/WildPig2077/physical-ai26-course-project/pull/12)、[PR #44](https://github.com/WildPig2077/physical-ai26-course-project/pull/44)、[PR #48](https://github.com/WildPig2077/physical-ai26-course-project/pull/48) | 通過。6 項測試無跳過，兩批 0/360 筆分歧，4 段寫入可追溯 | [幾何與實錄對帳](toy-blocks-success.md)。受控擺位不計教師成功率 |
| T016 · [PR #16](https://github.com/WildPig2077/physical-ai26-course-project/pull/16)、[PR #48](https://github.com/WildPig2077/physical-ai26-course-project/pull/48) | 控制對齊通過。測台 64/64 一致，固定命令空載與帶物重播的共用參數和軌跡一致 | [跨回合複測](engineering-diagnostics.md#t016-cross-reset)確認七組 162 對的控制參數一致。官方初角保留實牆時，首步角度有 9/18 對分歧，後牆接觸與起步穩定性由 T018 續驗 |
| T039 · [PR #43](https://github.com/WildPig2077/physical-ai26-course-project/pull/43) | 通過。`python -m pytest -q tests/test_toy_blocks_metrics.py` 共 44 項通過 | [共用評估](toy-blocks-metrics.md)涵蓋成功分母、計時、兩種 Jerk、配對與缺測。T040 接入正式紀錄，T041 決定流暢度算法 |

## 1　五個 PR 採用 Commit、完整變更檔案與現分支差異

五個 PR 共涉及 38 次檔案異動，去重後為 **30 個不重複檔案**（24 檔專屬單一 PR、6 檔跨 PR 重疊）。所有專屬檔在合併後至 `16aa6cc` 皆零後續變動；重疊檔之各方修改均完整保留於 `16aa6cc`。

| PR／Issue | 來源分支｜採用 Commit → 合併 Commit | 課程要求或官方預設 | 本組改動與完整變更檔案（相對 repo 根目錄；來源：Git 查核；`A` 新增／`M` 修改；共 30 檔） | 與現分支 `16aa6cc` 差異 |
|---|---|---|---|---|
| **#12**<br/>#2 | `fix/issue-2-toy-blocks-success`<br/>`ca54eb1` → `a0fa0d3` | 作業 §5.3、§5.7；公開評測採當下盒座標開區間 X (−14.25, 13.32)、Y (−9.59, 9.32)、Z (0, 11) cm；原 State Machine 用世界軸 X/Y ±12、Z ±8 cm | **7 檔（3A／4M）**：`A` `packages/simulator/src/simulator/tasks/toy_blocks_collection/success.py`、`A` `tests/test_toy_blocks_success.py`、`A` `docs/entry-level/toy-blocks-success.md`、`M` `packages/simulator/src/simulator/tasks/toy_blocks_collection/toy_blocks_collection_env_cfg.py`、`M` `packages/simulator/src/simulator/datagen/state_machine/toy_blocks_collection.py`、`M` `scripts/datagen/generate.py`、`M` `docs/entry-level/engineering-alignment.md` | 已完整併入；4 專屬檔零後續變動，3 重疊檔保留本 PR 改動 |
| **#15**<br/>#3 | `fix/issue-3-bridge-contact`<br/>`b27da7f` → `9defa56` | 作業 §5.4；原 [Bridge.usd](../../packages/simulator/assets/scenes/living_room/objects/Bridge/Bridge.usd) 為單一 `convexHull`，原任務 ID `HCIS-ToyBlocksCollection-SingleArm-v0` | **16 檔（10A／6M）**：`A` `.gitattributes`、`A` `packages/simulator/assets/scenes/living_room/objects/Bridge/BridgeCompound.usda`、`A` `packages/simulator/src/simulator/tasks/toy_blocks_collection/bridge_compound_env_cfg.py`、`A` `scripts/datagen/build_bridge_collision.py`、`A` `scripts/diagnostics/bridge_contact.py`、`A` `scripts/diagnostics/measure_bridge_contact.py`、`A` `tests/test_bridge_collision.py`、`A` `docs/entry-level/bridge-collision.md`、`A` [`docs/entry-level/bridge-contact.png`](figures/bridge-contact.png)、`A` [`docs/entry-level/bridge-section.svg`](figures/bridge-section.svg)、`M` `packages/simulator/src/simulator/tasks/toy_blocks_collection/__init__.py`、`M` `scripts/datagen/generate.py`、`M` `AGENTS.md`、`M` `docs/entry-level/engineering-alignment.md`、`M` `docs/entry-level/experiment-log-template.md`、`M` `docs/entry-level/experiment-protocol.md` | 已完整併入；11 專屬檔零後續變動，5 重疊檔保留本 PR 改動 |
| **#16**<br/>#6 | `fix/issue-6-align-joint-damping`<br/>`697ec06` → `505b397` | [Franka 模板](../../packages/simulator/src/simulator/tasks/template/single_arm_franka_cfg.py)與 [rollout.py](../../scripts/rollout.py) 手臂阻尼 4 N·m·s/rad、夾指 100 N·s/m；原積木 State Machine 第 285 行呼叫 `write_joint_damping_to_sim(damping=10.0)` | **7 檔（5A／2M）**：`A` `scripts/diagnostics/toy_blocks_damping.py`、`A` `scripts/diagnostics/measure_toy_blocks_damping.py`、`A` `tests/test_toy_blocks_damping.py`、`A` `docs/entry-level/damping-replay.md`、`A` [`docs/entry-level/damping-response.png`](figures/damping-response.png)、`M` `packages/simulator/src/simulator/datagen/state_machine/toy_blocks_collection.py`、`M` `docs/entry-level/engineering-alignment.md` | 已完整併入；5 專屬檔零後續變動，2 重疊檔保留本 PR 改動 |
| **#20**<br/>#17、#19 | `test/issue-19-rmpflow`<br/>`e0b7017` → `fb0014a` | 官方錄製與公開評測初始 J2＝−45°，動作為 7 軸絕對角度＋1 維夾爪（無額外速度目標） | **2 檔（2A／0M）**：`A` `scripts/diagnostics/toy_blocks_rmpflow.py`、`A` `docs/entry-level/rmpflow-wall-test.md` | 已完整併入；零重疊、零後續變動 |
| **#24**<br/>#4、#5、#18、#23 | `docs/entry-level-il-handoff`<br/>`3cb683b` → `e1ed1d2` | 課程 §5.4–5.8、§6.4 定義資料格式與公開評測；未規定本組內部分工與流暢度口徑 | **6 檔（0A／6M）**：`M` `AGENTS.md`、`M` `docs/entry-level/development-workflow.md`、`M` `docs/entry-level/engineering-alignment.md`、`M` `docs/entry-level/experiment-log-template.md`、`M` `docs/entry-level/experiment-protocol.md`、`M` `docs/robot-arm-control.md` | 已完整併入；合併後 6 檔均零後續變動 |

---

## 2　可獨立整合與切換單元

| 單元 | 來源 PR | 獨立性與切回方式 |
|---|---|---|
| **入盒幾何判定與稽核** | #12 | 判定共用 [success.py](../../packages/simulator/src/simulator/tasks/toy_blocks_collection/success.py)，與 #15／#16／#20 程式無耦合；`--audit_toy_blocks` 預設關閉 |
| **八段橋形資產與獨立任務** | #15 | 獨立任務 `HCIS-ToyBlocksCollection-BridgeCompound-SingleArm-v0`；切回 `--task HCIS-ToyBlocksCollection-SingleArm-v0` 即回官方單一凸包 |
| **積木示範移除阻尼覆寫** | #16 | 僅刪 [toy_blocks_collection.py](../../packages/simulator/src/simulator/datagen/state_machine/toy_blocks_collection.py) 1 行覆寫，獨立測台可單獨驗證；若對照原版阻尼須重啟模擬器程序 |
| **RMPflow 獨立診斷** | #20 | 完全獨立腳本 [toy_blocks_rmpflow.py](../../scripts/diagnostics/toy_blocks_rmpflow.py)，未改動任務、狀態機、錄製或評測程式 |
| **純 IL 分工與量測文件契約** | #24 | 純文件規格，對執行期零影響；對應實作由後續 US1、US5 任務承接 |

---

## 3　檔案重疊、合併差異與整合風險／缺口

### 3.1　檔案重疊與合併差異

- **檔案重疊（6 檔）**：`docs/entry-level/engineering-alignment.md`（#12／#15／#16／#24）、`AGENTS.md`（#15／#24）、`docs/entry-level/experiment-log-template.md`（#15／#24）、`docs/entry-level/experiment-protocol.md`（#15／#24）、`packages/simulator/src/simulator/datagen/state_machine/toy_blocks_collection.py`（#12／#16）、`scripts/datagen/generate.py`（#12／#15）。
- **合併結果查核**：五筆合併提交（`a0fa0d3`、`9defa56`、`505b397`、`fb0014a`、`e1ed1d2`）經 `git show --remerge-diff --stat` 查核各自皆無差異；不就合併當下之歷史操作方式作額外推論。

### 3.2　整合風險與測試／文件缺口

- **未採用分支舊局部副本紀錄（待 T019／T020 於整合版實測，不作因果推論）**：未採用分支 `test/issue-6-damping`（`7aa05c5`）在舊 PR #11（`468a459`）+ PR #12（`ca54eb1`）局部副本上，以舊 State Machine 測試 `HCIS-ToyBlocksCollection-BridgeCompound-SingleArm-v0`（seed 17，每條件分母 5 回合），改為 Rollout 阻尼 4／100 後，預設偏移 `(−5, −10) mm` 與候選 `(0, 0) mm` 之三顆末步入盒成功數均為 **0/5**（原版阻尼 10／10 分別為 3/5 與 5/5；第 480 步綠塊升高 >50 mm 亦為 0/5，文中另記兩種偏移皆觀察到綠塊翻倒）。該數據取自舊 #11 局部副本與舊 State Machine，且手臂與夾指阻尼同步改動，不可推論為 PR #15 × PR #16 造成翻倒；整合版實際整臂表現留待 T019／T020 實測。
- **阻尼覆寫跨 reset 殘留**：[damping-replay.md](damping-replay.md)（`8d35ebf` 舊證據）顯示原版 `write_joint_damping_to_sim` 在 `reset()` 後仍維持 10／10，對照不同阻尼版本須以全新模擬器程序執行。
- **舊分支啟動腳本警示**：本機既有 `C:\physical-ai26-course-project\sim51\run_blocks.py` 固定導向舊工作樹（`repo`、`issue-2-success`、`issue-3-collision`），**不可用來驗證 `16aa6cc` 整合版**；執行模擬器回歸須在目標工作樹以正確路徑啟動（環境路徑與入口限制詳見 [execution-readiness.md](execution-readiness.md)）。
- **`Makefile` 未納入三項 PR 測試**：[Makefile](../../Makefile) 的 `make test` 僅列 6 項上游測試，未包含 `tests/test_toy_blocks_success.py`、`tests/test_bridge_collision.py`、`tests/test_toy_blocks_damping.py`（亦未含 `test_figures.py`、`test_render.py`）。
- **工作樹子模組缺口（供 T015 紀錄）**：`tests/test_toy_blocks_success.py` 已存在，但目前工作樹 `il-readiness/dependencies/IsaacLab` 為空；執行時須設 `ISAACLAB_ROOT` 指向已初始化之 `4df6560` 原始碼，否則會跳過全數測試。
- **既有文件兩處舊路徑／行號偏移**：[damping-replay.md](damping-replay.md) 八段對照範例仍寫外部路徑 `../bridge-pr15/.../BridgeCompound.usda`，於 `16aa6cc` 可直接改指本倉 `packages/simulator/assets/scenes/living_room/objects/Bridge/BridgeCompound.usda`；[robot-arm-control.md](../robot-arm-control.md) 第 161 行所引 `toy_blocks_collection.py#L436-L488` 與 `generate.py#L283` 因 PR #12／#15／#16 增減行數略有偏移（相對檔路徑仍有效）。

---

## 4　未採用項（未併入分支與未定案功能）

| 類別／項目 | Commit 或來源 | 狀態與差異 | 未採用原因／目前定位 |
|---|---|---|---|
| `fix/issue-3-bridge-physics`（舊 PR #11） | `468a459`（本機分支／`issue-3-pr`） | 含 `bridge_probe.py`、`test_bridge_probe.py`、`generate.py` 之 `--bridge_probe`/`--bridge_grasp_xy`、`bridge-official.png`/`bridge-compound.png` | 由 PR #15（`b27da7f`）無侵入獨立夾具方案取代；註：[bridge-collision.md](bridge-collision.md) 仍以 GitHub URL 連至該 commit 兩張 PNG |
| `test/issue-6-damping` | `7aa05c5`（本機與 `origin/test/issue-6-damping`） | 含報告與圖檔，無獨立重播診斷腳本 | 由 PR #16（`697ec06`）具獨立測台之版本取代 |
| 早期原點分支與本機 `main` | `85a3c3b`（`fix/toy-blocks-*`）、`8d35ebf`（`docs/toy-blocks-physics-controls`）、`e7cc95b`（本機 `main`） | 無超越已合併主線的新提交；本機 `main` 落後 `origin/main` | 開新分支應一律以 `origin/main` 為準 |
| `BridgeCompound` 任務與 0.2 mm 接觸偏移 | PR #15（已合併檔內） | 獨立候選任務；`--narrow` 僅供診斷 | 尚未經整臂抓放與堆疊驗收凍結；0.2 mm 依 `AGENTS.md` 禁止作為任務預設 |
| 他項任務阻尼覆寫 | PR #16（未改動） | `cup_stacking.py`（L200）與 `cutlery_arrangement.py`（L239）仍保留 `write_joint_damping_to_sim` | 本組 Entry Level 僅選積木入盒，未擴大修改無關任務 |
| RMPflow 控制器與 7 軸速度目標 | PR #20（已合併檔內） | `8d35ebf` 舊證據 7 輪抓放僅 1/7 成功、每輪前 35 步 30 步碰牆，使用物件真值與額外速度目標 | 僅作診斷與候選教師，不採用為預設錄製控制器或學生介面 |
| PR #24 規格對應實作與待定數值 | PR #24（文件規格） | `attempts.csv`、`rollout_cases.csv`、`cases.jsonl`、`scenes.jsonl`、配對與 RMS Jerk 模組尚未實作 | 3×3 格每格 5 筆為範例；正式教師／模型／位置區／預算／容差皆待定 |

---

## 5　官方評測與原始資產保護核對

**核對準則**：官方評測與原始資產保護以 **`git diff --name-status e7cc95b..HEAD -- eval/ packages/simulator/assets/` 僅允許出現 `A packages/simulator/assets/scenes/living_room/objects/Bridge/BridgeCompound.usda`、其餘原始檔零改動為準**。文字檔在 Windows 工作目錄檢出為 CRLF 時，工作檔雜湊與 Git 物件庫 LF 位元組不同，跨平台比對一律以 `git show HEAD:<path>` 原始位元組雜湊為基準。

| 保護檔案（相對 repo 根目錄） | 相對 `e7cc95b` 差異（來源：Git 查核） | Git 原始位元組 SHA-256（來源：`git show 16aa6cc:<path>`；格式：64 位十六進位） | 可否調整 |
|---|---|---|---|
| `eval/toy_blocks_collection_eval.py` | 零差異（最後提交 `8488e93`） | `e14a0997c2c786ecbf1511824ad2f3ed17d164f7793d1e38441e28088ddb0813`（LF；註：Windows CRLF 檢出為 `3a28c1d381ac83b10d679ee5943126c708ce1c51d243155cc0cae0d12cc9f811`，僅差換行） | 否（官方評測） |
| `packages/simulator/assets/scenes/living_room/objects/Bridge/Bridge.usd` | 零差異（最後提交 `8488e93`） | `a653965d24402e6b7a4f895f342c48459274e7c95a1f5396325f7fa6e6b0648b` | 否（原始資產） |
| `packages/simulator/assets/scenes/living_room/objects/Cylinder/Cylinder.usd` | 零差異 | `95e36e240eef8b33db7453cf0f3a4c53a2127d85e87f3f3b34c0454dfdbc0a4e` | 否（原始資產） |
| `packages/simulator/assets/scenes/living_room/objects/Triangle/Triangle.usd` | 零差異 | `ea0755103ca4d3c6f6f714ce3ffaa07fe6a0033836149f73d93abf8755cc0592` | 否（原始資產） |
| `packages/simulator/assets/scenes/living_room/objects/Storage_Box/storage_box.usd` | 零差異 | `c30028c32fea07448345870e4ae99462aa146aeb6145048cd5c3f4b20f77da7e` | 否（原始資產） |
| `packages/simulator/assets/scenes/living_room/objects/Bridge/BridgeCompound.usda` | 新增 138 行（PR #15 `b27da7f`） | `447d11636898424911f081eab36ae7f12844ebc5ca6679cf2e6983a7adfc2c2e`（`.gitattributes` 鎖定 LF） | 可（獨立候選資產） |

另經 `git diff e7cc95b..16aa6cc` 查核：`single_arm_franka_cfg.py`、`scripts/rollout.py`、`lerobot_recorder.py`、`episode_buffers.py`、`rollout_log.py`、`Makefile`、`requirements-sim.txt` 皆零差異；`toy_blocks_collection_env_cfg.py` 僅重構 `toys_in_box` 共用 `success.py`（三軸區間 `(-0.1425, 0.1332)`、`(-0.0959, 0.0932)`、`(0.0, 0.11)` 與公開評測逐字一致，官方取樣中心／±5 cm／0.100 kg 質量未變）。

---

## 6　可重跑回歸指令清單

所有指令假定於目標工作樹根目錄（例如 `il-readiness`）執行；不可使用舊入口 `sim51/run_blocks.py` 替代。各模擬器指令均已對照對應腳本的 `argparse`／`AppLauncher` 參數核對。

| 對象 | Shell、環境與指令來源 | 可執行回歸指令或倉庫精確入口 | 檢核重點與界線 | `16aa6cc` 狀態 |
|---|---|---|---|---|
| **PR #12／#16 離線**（T015／T045） | Windows PowerShell 5.1＋本機 `sim51`（設 `ISAACLAB_ROOT`）；來源：[execution-readiness.md](execution-readiness.md) 第 5 節 | 直接執行 [execution-readiness.md](execution-readiness.md) 第 5 節第 4 段 `sim51` 無快取 `pytest` 指令（涵蓋 `tests/test_toy_blocks_success.py`、`tests/test_toy_blocks_damping.py`） | 確認 **0 skipped** 且退出碼 `0`；其他上游測試與環境受阻見 T001 | **2026-12-22 複驗通過**：#12 **6/6**、#16 **1/1**（皆 exit `0`） |
| **PR #15 離線**（T045） | Windows PowerShell 5.1＋本機 `.venv-blocks-checks`（含 `usd-core`/`pxr`）；來源：[execution-readiness.md](execution-readiness.md) 第 5 節 | 直接執行 [execution-readiness.md](execution-readiness.md) 第 5 節第 4 段 `.venv-blocks-checks` 指令（含 `tests/test_bridge_collision.py`） | 確認 **0 skipped** 且退出碼 `0`；勿跑 `build_bridge_collision.py` 免覆寫資產 | **2026-12-22 複驗通過**：#15 **6/6**（exit `0`） |
| **上游既有離線**（T022／T045） | Linux Bash＋官方開發環境 `.venv`；來源：[Makefile](../../Makefile)、[development-workflow.md](development-workflow.md) | `make test`；報表另跑 `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 uv run --extra dev pytest tests/test_figures.py tests/test_render.py` | 涵蓋 `Makefile` 6 支上游測試與 2 支報表測試；本機 Windows 缺 `.venv`／`rdflib`／`make` 之分項實測見 [execution-readiness.md](execution-readiness.md) | 本機受環境限制未全跑（詳見 T001） |
| **PR #12 模擬器**（T015） | Linux Bash＋模擬環境 `.venv-sim`（Windows 須改對應環境與 D3D12 參數）；來源：[toy-blocks-success.md](toy-blocks-success.md) | `python scripts/datagen/generate.py --task HCIS-ToyBlocksCollection-SingleArm-v0 --num_envs 1 --num_demos 5 --seed 17 --device cuda --enable_cameras --audit_toy_blocks` | 檢視 `[toy-blocks-audit]` JSON 且無 `Success check failed`；**本指令未帶 `--record`，僅查幾何判定，不驗 LeRobot 實際保存與回讀**（八段對照可改 `--task HCIS-ToyBlocksCollection-BridgeCompound-SingleArm-v0`） | `8d35ebf` 舊證據 0 分歧；**`16aa6cc` 未驗證** |
| **PR #15 模擬器**（T019／T022） | Linux Bash＋模擬環境 `.venv-sim`；來源：[bridge-collision.md](bridge-collision.md)「重跑與判讀」 | 完整 6 批腳本見 [bridge-collision.md](bridge-collision.md)；單批最小指令：`python scripts/diagnostics/bridge_contact.py outputs/bridge-validation/x60` 接 `python scripts/diagnostics/measure_bridge_contact.py --csv outputs/bridge-validation/measurements.csv outputs/bridge-validation/x60` | 確認產出 `trace.npz` 與 `ALL_DONE`（每批 136 項）；獨立夾具測試不涵蓋整臂抓取與堆疊 | `8d35ebf` 舊證據 6 批 816 項；**`16aa6cc` 未驗證** |
| **PR #16 模擬器**（T016／T022） | Linux Bash＋模擬環境 `.venv-sim`；來源：[damping-replay.md](damping-replay.md)「重跑方式」 | 完整對照見 [damping-replay.md](damping-replay.md)；基本對齊：`python scripts/diagnostics/toy_blocks_damping.py outputs/damping-basic native_0`、`python scripts/diagnostics/toy_blocks_damping.py outputs/damping-basic aligned_0` 接 `python scripts/diagnostics/measure_toy_blocks_damping.py outputs/damping-basic`（八段對照加 `--compound packages/simulator/assets/scenes/living_room/objects/Bridge/BridgeCompound.usda`） | 每批獨立新程序並確認 `ALL_DONE`；比對配對一致數與 PhysX 阻尼讀回值 | `8d35ebf` + `b27da7f` 舊證據 80/80 一致；**`16aa6cc` 未驗證** |
| **PR #20 模擬器**（T018／T020） | Linux Bash＋模擬環境 `.venv-sim`（Windows 另依報告加 `--kit_args="--/app/vulkan=false --d3d12 --/renderer/multiGpu/enabled=false"`）；來源：[rmpflow-wall-test.md](rmpflow-wall-test.md) | `python scripts/diagnostics/toy_blocks_rmpflow.py --headless --device cuda:0 --mode forward --blind --output outputs/rmp/blind`、`python scripts/diagnostics/toy_blocks_rmpflow.py --headless --device cuda:0 --mode forward --output outputs/rmp/wall`、`python scripts/diagnostics/toy_blocks_rmpflow.py --headless --device cuda:0 --mode pick --order 102 --seed 17 --output outputs/rmp/pick17` | 檢查 `result.json` 與 `trace.npz`；不當作官方 Rollout 成績 | `8d35ebf` 舊證據；**`16aa6cc` 未驗證** |
| **PR #24 文件回歸**（T045） | 跨平台 Git＋Python；來源：[development-workflow.md](development-workflow.md) | `git diff --check e7cc95b..HEAD -- AGENTS.md docs/entry-level/development-workflow.md docs/entry-level/engineering-alignment.md docs/entry-level/experiment-log-template.md docs/entry-level/experiment-protocol.md docs/robot-arm-control.md` 並檢查 6 檔內所有相對連結指向存在檔案 | 退出碼 `0`、0 尾端空白、0 斷鏈；契約對應之嘗試追蹤與指標模組待後續 US1／US5 實作後另驗 | **已查核通過**（退出碼 `0`、0 斷鏈） |
| **官方保護檢查**（T045） | 跨平台 Git；來源：[AGENTS.md](../../AGENTS.md) | `git diff --name-status e7cc95b..HEAD -- eval/ packages/simulator/assets/` 與 `git diff --check e7cc95b..HEAD` | 僅允許出現新增之 `BridgeCompound.usda`，其餘官方檔零差異且空白檢查退出碼 `0` | **已查核通過** |

---

## 7　證據分界與未驗證範圍

- **已於 `16aa6cc` 確認之事實（2026-12-22）**：
  - **離線 `pytest` 複驗**：於 `il-readiness`（`16aa6cc`）使用 `sim51` 通過 PR #12（`test_toy_blocks_success.py` **6/6**）與 PR #16（`test_toy_blocks_damping.py` **1/1**），使用 `.venv-blocks-checks` 通過 PR #15（`test_bridge_collision.py` **6/6**），兩批皆 exit `0`（完整命令見 [execution-readiness.md](execution-readiness.md) 第 5 節；其餘測試與環境缺口見 T001）。
  - **Git 與靜態查核**：確認 5 個目標 PR 共 30 個變更檔與 6 檔重疊；五筆合併提交各自 `git show --remerge-diff --stat` 無差異；`eval/toy_blocks_collection_eval.py`、4 份原始 USD 與 7 份核心控制／錄製／設定檔相對 `e7cc95b` 零差異（並校驗 `git show 16aa6cc:<path>` 原始位元組 SHA-256）；`toy_blocks_collection.py` 無 `write_joint_damping_to_sim` 呼叫（`cup_stacking.py` L200、`cutlery_arrangement.py` L239 維持原樣）；`success.py` 與公開評測三軸開區間一致；PR #24 6 檔與本檔之 `git diff --check` 及相對連結檢查皆無異常。
- **舊證據（`8d35ebf` 或局部副本，未於 `16aa6cc` 重跑）**：PR #12／#15／#16／#20 報告內之模擬器實測與未採用分支 `7aa05c5` 之舊 #11 局部副本紀錄，均不可當作 `16aa6cc` 整合後之模擬驗證。
- **尚未驗證範圍**：`16aa6cc` 整合版尚未啟動 Isaac Sim 5.1.0 重跑任何模擬器回歸（PR #12 稽核與 LeRobot 寫入回讀、PR #15 獨立夾具與整臂接觸、PR #16 阻尼對照、PR #20 避牆／抓放）；上游開發環境完整 `make test` 與報表測試受本機環境缺口阻擋（見 [execution-readiness.md](execution-readiness.md)）；遠端 GitHub 在最後一次本機 fetch 之後的即時 PR／Issue 動態未連線查詢。
