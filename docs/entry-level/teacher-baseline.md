# 積木入盒｜教師基準與單項改進（T030–T031）

**狀態：開發案例與比較規則草案，待重設複驗及雙方確認。** T029 小批交接與 T041 實測量測通過後，由 WildPig2077 跑正式基準與改版，KamiTing 複核八維重播。本頁的候選座標和回合數供開發比較，正式資料的取樣範圍、切分與預算由 T032 定案。開發試跑結果見本文末節。[任務清單](tasks.md#c-教師最佳化) · [驗收矩陣](validation-matrix.md) · [教師與示範 #4](https://github.com/WildPig2077/physical-ai26-course-project/issues/4)

> 本輪送審核對：以 `5bde8d9` 整理既有 `teacher-dev` 工作樹；下列 Windows／Isaac Sim 數據沿用工作樹原紀錄，本輪未重新執行模擬器。Linux 一般環境離線回歸 187 項通過，含 LeRobot 逐筆封口及雙相機回讀；原始大型證據留在本機，供後續複核。J2 −26° 是教師端診斷選項，尚未取代 PR #52 的共用姿態候選。

## 比較依據與控制條件

| 項目 | 課程要求或官方預設 | 本組設定與驗證 |
|---|---|---|
| 錄製（§2.1、§5.4） | 官方錄製以 State Machine 示範。三顆各自相對中心在 X、Y 各抽 ±0.05 m。 [錄製設定](../../packages/simulator/src/simulator/tasks/toy_blocks_collection/toy_blocks_collection_env_cfg.py) | T030 第一輪使用原版 State Machine 與 BridgeCompound 任務預設的隨機重設。後續配對複測沿用同一任務並還原已記錄的實際情境。回讀生效資產、物理、控制、相機、盒子起點、光照及指令。 [工程對齊 A–C](engineering-alignment.md) |
| 評測（§5.3、§5.7） | 公開程式在 60 s 內以三顆根節點同時落入盒內指定範圍為成功。 [公開評測程式](../../eval/toy_blocks_collection_eval.py) | 自主比較沿用公開幾何判定與 60 s 時限。逐環境記 reset 完成、首次達標與結束步。放手後另查完整入盒、穩定性和觀察窗。 [工程對齊 D](engineering-alignment.md) |
| 分析（§6.1、§6.4） | 說明失敗原因與改進前後結果。 | T030 保存全部嘗試。T031 依可回看的失敗證據改一項行為，以同案例複測。以 T041 定版量測重算三項指標，依跑前約定判斷取捨。 [實驗流程 §4–5](experiment-protocol.md) |

## 第一輪 T030｜隨機環境的 State Machine 基準

| 教師示範來源 | 開發順序與驗證 |
|---|---|
| 原版 State Machine | 第一輪唯一來源。使用任務正常 reset 的隨機取樣，抽樣規則與預定嘗試數先記入批次設定。以逐次紀錄核對每回合實際初態、結果及保存索引。 [狀態機錄製指南](../data_collection.md#2-record-with-the-state-machine) |
| 人工操作 | 後續以遙操作自行蒐集。同樣使用 T004 逐次紀錄。批次 manifest 記操作者，程式記控制方式與保存或捨棄的決定，分列幾何成敗、寫入與採用數。 [人工示範逐次紀錄](../data_collection.md#積木入盒人工示範的逐次紀錄) |
| RMPflow | 後續的獨立候選。按版本及控制模式另存，檢查完整抓放、避障及八維重播。 [RMPflow 診斷](rmpflow-wall-test.md) |

第一輪沿用錄製任務的預設分布。每次重設由程式在各顆官方錄製中心的 X、Y 各取樣 ±5 cm，光照和指令形式也依原設定取樣。收納盒初始 XY 按任務預設為 (3.00, 0.80) m，盒位隨機化依[盒位取樣提案](position-sampling-proposal.md)另跑。沿用相同的資產與物理設定。 [錄製環境設定](../../packages/simulator/src/simulator/tasks/toy_blocks_collection/toy_blocks_collection_env_cfg.py)

逐筆保存 seed、reset 與首筆有效影格的實際位置與條件。基準成績納入全部有效嘗試，並另列中止、實際寫入和品質採用。日後比較改版時，從隨機抽得的案例凍結開發清單，依實際初態配對並保留超出容差的紀錄。單靠同 seed 無法確認配對。 [逐次紀錄](attempt-record-contract.md) · [實驗流程 §5.3](experiment-protocol.md)

### 後續怎麼蒐集

先在模擬器環境跑原版 State Machine 小批。以下是本機開發範例，`5` 是預定嘗試數，實際保存可能較少。每次新批次換資料集與批次名稱。先依 T003 範本記下執行版本、實際 Python、Isaac Lab、任務 ID、seed 和設定。

```bash
python scripts/datagen/generate.py \
  --task HCIS-ToyBlocksCollection-BridgeCompound-SingleArm-v0 \
  --num_envs 1 --num_demos 5 --seed 17 --device cuda --headless \
  --enable_cameras --record --use_lerobot_recorder \
  --lerobot_dataset_repo_id local/blocks-sm-dev-001 \
  --attempt-log-dir outputs/entry-level/blocks-sm-dev-001 \
  --contact-log outputs/entry-level/blocks-sm-dev-001/contacts.jsonl
```

接觸診斷目前用單環境逐步讀整臂對後牆、收納盒及三顆積木的 PhysX 力。第 0 列保存 reset 初態。第 1 步起保存下令後的接觸、八維命令及教師階段。先查看最初幾步的接觸是否延續自重設，再判讀抬升、搬運、放置和撤離的新增接觸。指尖與積木的接觸提供夾持證據，需配合階段與動作判讀。接觸量測也可省略錄製選項單獨跑。此時保留診斷軌跡，無 LeRobot 示範可供回讀。

人工蒐集在 Isaac Sim 視窗進行，按 B 開始、N 送交保存、R 捨棄並重設。人工批次另用下列入口及資料集 ID。

```bash
python scripts/teleop.py \
  --task HCIS-ToyBlocksCollection-BridgeCompound-SingleArm-v0 \
  --teleop_device keyboard --device cuda --seed 17 \
  --enable_cameras --record --use_lerobot_recorder \
  --lerobot_dataset_repo_id local/blocks-teleop-dev-001 \
  --attempt-log-dir outputs/entry-level/blocks-teleop-dev-001
```

錄製完成後，在一般 Python 環境對每個批次各跑一次對帳。若資料集搬移，以 `--dataset` 指定實際目錄。

```bash
python scripts/analysis/summarize_attempts.py outputs/entry-level/blocks-sm-dev-001 --verify-first-frame
python scripts/analysis/summarize_attempts.py outputs/entry-level/blocks-teleop-dev-001 --verify-first-frame
```

按批次保存全部嘗試，核對結尾、首次達標、雙視角、首末影格、寫入索引及放手後品質。正式採用須以回讀的八維命令重播，並通過共用驗收。正式蒐集前由 T032 確認切分、目標筆數與預算；RMPflow 待完成八維示範錄製及重播驗收後，以自己的資料集與批次蒐集。本文命令都是開發小批，正式 T030／T031 比較仍依 T029、T041 放行。 [T003 執行紀錄](experiment-log-template.md) · [工程對齊 C](engineering-alignment.md) · [錄製和對帳指南](../data_collection.md)

### 原版 State Machine 隨機重設試跑

使用本機 Windows Isaac Sim 5.1.0／DirectX 12、BridgeCompound、雙相機與 seed 17，從 `3aa7b9e` 加上本分支共用紀錄讀值的改動執行一個預定嘗試。實際 reset 局部 XY（m）為綠橋 (3.2409, 0.9560)、藍圓柱 (3.4145, 0.7810)、紅三角 (3.4805, 0.9497)，盒位 (3.0000, 0.8000)。

第 2430 步結尾判定為 false。Recorder 累計 2425 筆有效影格後捨棄，寫入 0 筆，T012 對帳通過。這個入口尚缺首次達標量測，整回合任務結果按契約記為 unknown。此批為隨機錄製流程前測，原始紀錄與重跑指令位於 `outputs/entry-level/state-machine-random-smoke/`。這筆錄製未啟用接觸量測。

### 人工入口輸出驗證

本機以 Windows Isaac Sim 5.1.0／DirectX 12、BridgeCompound、seed 17 和雙相機，在 `3aa7b9e` 加上本分支改動的版本執行人工入口。診斷腳本觸發正常控制迴圈中的保存、捨棄與手動中止。回合輸入為固定的手臂目標，供驗證寫入及紀錄流程。

| 腳本測例 | 操作者結尾判定 | 公開幾何結尾判定 | Recorder 及回讀結果 |
|---|---|---|---|
| 8 步後按 N | 保存 | false | 已寫入 episode 0，首列及索引對帳通過，採用數 0。 |
| 8 步後按 R | 捨棄 | false | 丟棄，沒有索引。 |
| 2 步後手動中止 | 未執行 | false | 中止，沒有有效影格或索引。 |

額外在控制前觸發 reset，確認未增加嘗試列。3 筆已開始的嘗試，1 筆操作員判保存，1 筆寫入，0 筆採用。T012 的 `--verify-first-frame` 對帳通過，原始證據位於 `outputs/entry-level/teleop-attempt-smoke/`。鍵盤實際操作的抓放成功與放手品質待人工蒐集時驗證。

## 固定擺位診斷案例

以官方錄製中心當對照。每列只移動一顆積木的一個軸，候選偏移為 ±0.04 m，位於官方錄製範圍內，便於回查哪個起點變化伴隨失敗。橋形沿 X 朝靠盒及反方向各取一點，圓柱沿 Y 取兩點，三角柱沿 X 取兩點。這一批固定收納盒初始 XY 為 (3.00, 0.80) m，依官方錄製設定。盒位單獨變動、聯合取樣和途中位移依[盒位取樣提案](position-sampling-proposal.md)另設開發情境。這批刻意選取的擺位供失敗重現與單項改動診斷，第一輪基準使用上一節的隨機環境。

| 候選 `case_id` | 綠橋 Root XY（環境局部 m，可調） | 藍圓柱 Root XY（環境局部 m，可調） | 紅三角 Root XY（環境局部 m，可調） |
|---|---:|---:|---:|
| `dev-center` | (3.25, 0.95) | (3.40, 0.80) | (3.50, 0.90) |
| `dev-green-x-low` | (3.21, 0.95) | (3.40, 0.80) | (3.50, 0.90) |
| `dev-green-x-high` | (3.29, 0.95) | (3.40, 0.80) | (3.50, 0.90) |
| `dev-blue-y-low` | (3.25, 0.95) | (3.40, 0.76) | (3.50, 0.90) |
| `dev-blue-y-high` | (3.25, 0.95) | (3.40, 0.84) | (3.50, 0.90) |
| `dev-red-x-low` | (3.25, 0.95) | (3.40, 0.80) | (3.46, 0.90) |
| `dev-red-x-high` | (3.25, 0.95) | (3.40, 0.80) | (3.54, 0.90) |

### 固定案例的重設與複驗

1. 在本機模擬器以獨立開發設定覆寫各案例的三顆根位置，每次 reset 套用指定案例的 XY。例行隨機取樣使用的 seed 一併記錄以便追查。沿用官方錄製初始 Z 0.45 m 與各物件朝向，固定機械手臂初值及盒子姿態。先跑中心案例，讀回生效的位姿、速度、光照與指令，再用同樣檢查逐案確認。固定清單如何接入正式錄製，待 T040 正式接線後用實際入口驗證。 [BridgeCompound 設定](../../packages/simulator/src/simulator/tasks/toy_blocks_collection/bridge_compound_env_cfg.py) · [重設程式](../../packages/simulator/src/simulator/utils/domain_randomization.py) · [T040 PR #45](https://github.com/WildPig2077/physical-ai26-course-project/pull/45)
2. 逐案查實際碰撞幾何、支撐與靜置沉降。三顆 Root XY 的兩兩距離可用歐氏距離做離線初篩，和官方重抽門檻 0.08 m 比較。靜置複驗須另外查物件穿插、盒子干涉、起始入盒與無操作沉降入盒。場景有效後出現的夾空、碰盒或逾時，保留為教師失敗。 [初始場景有效性](split-contract.md#4-初始場景有效性) · [取樣診斷](position-sampling-proposal.md#3-審查實測與離線試算)
3. 雙方在正式 T030 前確認案例、重複數、配對容差、放手後觀察窗及三指標的可接受退步幅度，並附 T029、T041 通過證據。保存案例版本、清單 SHA-256、各輪 `case_id + repeat_id` 和重跑命令。正式錄製回讀時另記首筆有效影格，切分依 T006 規則查開發案例與訓練、保留的近似重複。 [切分契約](split-contract.md) · [批次範本](experiment-log-template.md)

**既有局部診斷。** PR #37 的五組固定起點從藍色放置開爪後開始，適合複驗轉向綠塊時的右指碰盒。依原文件還原關節位置與速度、物件姿態和手掌目標，再記首次接觸與到位結果。這些回合記為局部診斷，正式基準統計只計完整任務。 [診斷與重設方式](rmpflow-box-contact.md#給教師端的五組測試起點) · [固定起點 JSON](rmpflow-box-starts.json)

## 逐次結果與比較方式

依 T003、T004 索引保存批次設定、實際初態、逐步動作、實測關節位置與速度、物件及盒子位姿、失敗階段和可回看的軌跡。分開記首次達標、結尾入盒、Recorder 寫入與放手後品質。以 `run_id + round_id + env_id` 對回原始證據，並用 `case_id + repeat_id` 核對跨版實際條件。記錄無法配對的回合與原因。[逐次紀錄規格](attempt-record-contract.md) · [驗收矩陣 §7](validation-matrix.md)

| 指標（本組規則與單位） | 計算與驗收 |
|---|---|
| 自主成功率（%，固定公式） | 每版以 `100 × S / (S + F)` 計算。S 為 60 s 內達標，F 為有效失敗，含逾時。中止、缺測與未執行另列。配對差為 `100 × (僅改版成功 − 僅基準成功) / P` 個百分點，P 為雙方都有有效結果的對數，含雙敗。 |
| 完成時間（模擬 s，固定起訖） | reset 完成至首次達標，以經過的步數乘以每步模擬時間。報成功回合中位數與有效筆數。 |
| 流暢度（算法與單位待 T041） | 依 T041 核定的取樣、濾波與算法重算。若採七軸速度 RMS Jerk，單位為 rad/s³。報成功回合中位數、有效筆數及缺測原因。 |

時間與流暢度各以雙成功且該項都有量測的配對，逐對算改版減基準，再報差值中位數與有效對數。分母為零或無有效對時填 N/A。三項指標並列。 [實驗流程 §5.2–5.3](experiment-protocol.md)

## T031 改動、重播與採用決定

1. 依 T030 軌跡及失敗階段，選一項對準、夾持、越盒緣、放手或等待行為調整。若採用 State Machine 改版，修改[積木狀態機](../../packages/simulator/src/simulator/datagen/state_machine/toy_blocks_collection.py)。若評估 RMPflow，使用[隔離入口](../../scripts/diagnostics/toy_blocks_rmpflow.py)，另記教師版本與控制模式並獨立統計。
2. 用已凍結的案例與設定重跑，保存前後差異及仍失敗的案例。逐顆核對實際夾持對象及搬運、釋放前的盒位變化。從改版實際寫入的 LeRobot 讀回七軸絕對角度與夾爪命令，對齊首筆命令前狀態後依 T026 容差重播。核對關節、末端、夾爪、物件及抓放結果。重播僅使用回讀的八維命令。需依賴額外七軸速度才能重現的批次隔離供診斷。 [工程對齊 C](engineering-alignment.md#教師示範能否只靠八維動作重現)
3. 記下選定教師版本、採用理由與該版八維重播證據。若單項改動無改善，可沿用已通過重播的基準。確認後把版本和證據交給 T035 正式蒐集。 [驗收矩陣 §5](validation-matrix.md)

| 待回填的交付 | 目前狀態 |
|---|---|
| T029、T041 通過證據與凍結清單 | 待交接驗收與本機重設複驗。 |
| T030 基準批次索引、三指標與失敗證據 | 待執行。 |
| T031 改動、配對結果、八維重播及採用理由 | 待 T030 證據。 |

## 本機開發試跑｜固定中心與綠橋夾持

以 `289cbfc` 匯出的專案原始碼，在 Windows 的 Isaac Sim 5.1.0／DirectX 12 執行 `dev-center`。使用 BridgeCompound、單環境、seed 17、每步 1/60 s，從 reset 讀回三顆積木的官方錄製中心和盒位 (3.00, 0.80) m。使用同一狀態機設定及八維介面，逐步保存物件位姿、實測關節位置與速度、手掌位置及命令。逐步查三顆根節點是否同時達標，至教師結束、物件掉出桌面或 60 s 時截斷。這批只用來定位失敗，放手後品質、示範寫入與八維回讀另外驗收。

基準在第 350 步結束接近，綠橋根節點高度約 394.3 mm，手掌與綠橋根節點沿 Y 約差 22.7 mm。閉爪末步為第 380 步，綠橋高度一度為 400.8 mm，雙指開口讀值約 26.7 mm。第 480 步抬升結束時，綠橋高度降至 366.7 mm，雙指開口剩約 0.2 mm。這段軌跡可定位綠橋未隨手抬起，接觸部位與夾持失效機制仍需接觸證據佐證。基準結尾藍、紅根節點在盒內，綠橋在盒外。

兩個單項原型各與同一基準比較。抬升原型在綠橋抬升階段沿用閉爪時的 XY 偏移 `(-0.005, -0.010) m`。閉爪前對準原型只把綠橋接近與閉爪共用的 Y 偏移從 `-0.010 m` 改為 `-0.035 m`，以測試手掌向負 Y 移動後，綠橋能否隨手抬起。[狀態機目標計算](../../packages/simulator/src/simulator/datagen/state_machine/toy_blocks_collection.py)

本機命令、原型和原始軌跡存於此工作樹的 `outputs/entry-level/teacher-dev-center/`。Windows 啟動記錄包含實際 Python、`simulator` 及 Isaac Lab 路徑。WSL 的另一次啟動在 PhysX 回退軟體求解後停在場景初始化，沒有回合資料。

| 本機診斷版本（每版 1 個有效回合） | 手掌減綠橋的閉爪前 Y（實測 mm） | 抬升末步綠橋 Root Z（實測 m） | 結尾達幾何判定的積木（實測） | 60 s 內三顆同時達標（成功數／有效回合） |
|---|---:|---:|---|---:|
| 原版 State Machine | +22.65 | 0.3667 | 藍、紅 | 0/1 |
| 綠橋抬升沿用 XY 偏移 | +22.65 | 0.3667 | 藍、紅 | 0/1 |
| 綠橋接近及閉爪 Y 再減 0.025 m | −20.21 | 0.6368 | 綠、藍、紅 | 1/1 |

以三份軌跡核對 reset 讀值一致，各保存第 0 至 2430 步。兩個原型的八維動作分別從第 381 步（抬升）與第 251 步（接近）開始與基準不同。Y 對準原型在第 2401 步首次三顆同時達標，完成時間為 2401 ÷ 60 ≈ 40.02 模擬秒。原版及抬升原型結尾均由教師正常結束且未達標，完成時間填 N/A。流暢度留待 T041 定版後比較。

Y 對準原型可用於下一批開發對照。此批只有一個固定擺位和 seed，採用前仍需用偏移案例及其他重複驗證、檢查不同初始盒位，並確認從 LeRobot 回讀的八維重播。原型在診斷入口切換，正式教師採用狀態維持待驗。

## 教師路徑避障交接｜#19、#4

KamiTing 處理共用初始姿態、錄製與 Rollout 的起步一致性及工程回歸（T018、T020–T022）。教師端由 WildPig2077 負責從共用初態開始的接近、夾持、抬升、搬運、釋放及撤離路徑，以及示範品質與八維重播（#4、T030–T031）。工程提供的候選初態需附驗收狀態。T018 的 J2 −35° 局部診斷姿態目前未通過正式採用驗收。[#19 工程分工與實測](https://github.com/WildPig2077/physical-ai26-course-project/issues/19#issuecomment-8121867222) · [#4 教師交接](https://github.com/WildPig2077/physical-ai26-course-project/issues/4#issuecomment-8121876230)

在 `main@3aa7b9e` 的 T018 固定命令測試，J2 目標 −35° 時，J1 −17° 與 +17° 的靜止對照各為 0/30 個接觸步，兩端之間的掃掠為 21/180 個接觸步。用原始 CSV 依端別、案例、物理步去重，錄製與 Rollout 各兩次均重算出相同結果。首次接觸在第 78 步，由 `panda_link3` 接觸牆面 `New47`。這批數值適用該次固定配置，教師實際抓放的碰撞頻率待量測。[T018 原始資料與雜湊](https://github.com/WildPig2077/physical-ai26-course-project/releases/tag/t018-wall-3aa7b9e)

| 教師工作 | 規則與驗證方式（開發提案） |
|---|---|
| 建立接觸基準 | 沿用 State Machine 的操作階段及八維介面，先加獨立逐步量測。用 T018 的靜止與掃掠案例檢查接觸辨識，再跑完整抓放，記錄實際連桿、障礙物、首次接觸步、接觸步數及所處階段。重設殘留接觸、教師途中新增接觸、正常指尖夾持與積木落盒各自記錄。 [整臂接觸診斷](../../scripts/diagnostics/toy_blocks_reset_contact.py) |
| 先試局部路徑修正 | 若完整基準重現碰撞，優先在該階段比較關節空間的可行過渡路徑。規劃時檢查整臂及持物在相鄰命令間的碰撞幾何，執行時用 PhysX 接觸對複驗實際路徑。以同初態和目標比較是否降低非預期接觸，同時核對放置、盒位偏移與完成時間。保留綠橋 Y 對準原型作獨立變因。 |
| 比較 RMPflow 候選 | PR #20 的指定往返顯示位置模式可避牆，但到位較慢。PR #37 顯示避牆之外還要查指尖與收納盒的接觸。若採 RMPflow，先在同案例測位置目標模式，核對到位時間、整臂接觸、持物與放手結果。 [RMPflow 避牆](rmpflow-wall-test.md) · [RMPflow 碰盒診斷](rmpflow-box-contact.md) |
| 驗收示範 | 測固定盒位、積木偏移及盒位變化。記錄成功率、完成時間與流暢度，另列放手後品質。從實際 LeRobot 示範回讀七軸絕對目標角與夾爪，重播核對抓放和避障是否重現。 [工程對齊](engineering-alignment.md) · [驗收矩陣](validation-matrix.md) |

本節已對帳 T018 原始附件，完整教師的單回合接觸量測見下節，路徑原型待配對複測。前節綠橋試跑只有關節及物件軌跡，未保存接觸對，所以三顆達標的回合仍不能判定整段是否碰牆。

### 隨機 State Machine 整臂接觸前測

Windows Isaac Sim 5.1.0、DirectX 12、BridgeCompound、seed 17、單環境、60 Hz。執行原版 State Machine，啟用 `--contact-log`，輸出第 0 步初態及第 1–2430 步的命令、階段和非零接觸對。下列分子按障礙物去重，同一物理步多個接觸對只計一次。這批關閉 Recorder，結尾未入盒，供教師路徑診斷。

| 對象 | 實測接觸步數／觀察步數 | 首次接觸（物理步、階段及連桿） |
|---|---:|---|
| 後牆 | 59/2430 | 第 1 步，前往綠橋上方，`panda_link3`。第 2–25 步無後牆接觸，第 26–83 步再次連續接觸。 |
| 收納盒 | 0/2430 | 此輪整臂未量到與收納盒的非零接觸。 |
| 綠橋 | 60/2430 | 第 317 步，接近階段。後續接觸包含手掌及雙指，需結合抓放軌跡判讀。 |

第 1 步接觸靠近重設，第 26 步為經過無接觸區間後再次量到的碰牆。下一項改動以綠橋前往上方的整臂過渡路徑為候選，保留相同實際初態做配對複測。原始接觸與重算存於 `outputs/entry-level/state-machine-contact-smoke/`。這筆只代表目前的一個隨機初態與教師版本。

### Generator 輸出整合驗證

使用 Isaac Sim 5.1.0、BridgeCompound、seed 17、雙相機及單環境，在隔離的測例中於第 7 物理步建立入盒幾何，第 14 步結束。測例控制物件位置，供驗證資料與計時鏈路。兩個回合均記得首次達標步 7，結尾判成功，分別寫入 episode 0 和 1。每筆回讀 9 列控制影格，逐筆核對八維動作、九維狀態、兩路 640 × 480 影片及首幀位置。T012 對帳 2/2 筆通過，品質採用 0 筆。原始證據位於 `outputs/entry-level/generator-validation-smoke/`。

新版 Generator 每筆成功示範獨立關閉 LeRobot Parquet 和影片分片。回歸另驗證已保存回合能在整批 Recorder 尚未結束時回讀。開始新批次才會使用這項輸出，舊的未封口 Parquet 仍需獨立處理。

### 人工錄製連續保存與中文路徑驗證

既有 `teleop2` 第 13 次嘗試在第 2974 步達標（2974 ÷ 60 ≈ 49.57 模擬秒），第二筆保存時在具有中文的路徑合併腕部影片，LeRobot 回報寫入未確認。控制時間和輸出狀態依 T004 分開記。

人工入口沿用逐 episode 寫入檢查點，兩路影片每筆各開新分片。在 Windows 作業區的中文路徑執行兩次受控保存，實際寫入 2 筆、產生 4 個 MP4，T012 首幀對帳通過。控制輸入是固定程式操作，當次採用 0 筆。測試證據在 `outputs/entry-level/teleop-unicode-smoke/`。

### 初始姿態後牆修正（開發候選）

原版積木入盒錄製環境與公開評測的 J2 初始角為 −45°。[T018 獨立診斷](engineering-diagnostics.md)量到原版初態重疊和首步後牆接觸。[Generator](../../scripts/datagen/generate.py) 可用 `--toy-blocks-reset-clearance` 將教師錄製環境的 J2 改為 −26°。[State Machine](../../packages/simulator/src/simulator/datagen/state_machine/toy_blocks_collection.py) 從環境讀取預設關節位置，批次紀錄保留 `robot_reset_j2_deg`。配對實驗仍用同一組固定種子及任務。日常隨機蒐集按既有方式選擇種子。

Windows Isaac Sim 5.1、BridgeCompound、GPU PhysX、60 Hz、seed 1798453994。固定積木、盒子、光照、文字及其餘起始關節。獨立診斷執行 Generator 前 120 個物理步，停用相機渲染，未錄成訓練資料。只要當步任一連桿對後牆的接觸力非零即計一步。

| 測試條件 | J2 重設讀值（°，可由錄製參數選擇） | 第一步後牆接觸 | 後牆接觸步數／觀察窗（步，實測） |
|---|---:|---|---:|
| 官方姿態 | −45 | 有 | 62／120 |
| 教師候選 | −26 | 無 | 0／120 |

同一組 −26° 條件另跑完整 2,430 個物理步，逐步檢查後牆配對力，實測接觸 0／2,430 步。
原始診斷與步號保存在本機 `outputs/entry-level/teacher-reset-clearance/`。後續以雙相機重新錄製小批，核對首幀、完整抓放與八維重播，再決定正式採用。
