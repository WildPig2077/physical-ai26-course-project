# 連續抓放與八維動作前測

[Issue #4](https://github.com/WildPig2077/physical-ai26-course-project/issues/4) · [工程對齊 C、D 節](../engineering-alignment.md) · [重跑程式](../../../scripts/diagnostics/continuous_motion/)

**手臂可以在移動中完成夾持和放手。只看有沒有入盒，會漏掉重播的軌跡偏移。** 這裡每次只搬一顆，從抓取附近開始。未測從 home 接近、三顆連續任務、RMPflow、相機、LeRobot 讀寫或學生閉迴路。下列分數均為本組診斷，不能推估位置泛化成功率。

## 閉爪和放手需要停住嗎？

[54 次逐次結果](physics.csv)中，三顆積木各有原位、世界 X 平移 −2、+2 mm 共九組條件。固定抓姿，不隨偏移補償。三組主對照均有額外速度回授。

| 動作 | 閉爪至首次抬高 5 mm | 放手方式 | 通過 |
|---|---:|---|---:|
| stop 原地閉爪，等 0.60 s 再抬 | 850–867 ms | 定點 | 9/9 |
| all 水平移動中閉爪並啟動抬升 | 250 ms | 搬運後另做水平掃動 | 9/9 |
| flow 同時閉爪、啟動抬升，0.70 s 起搬運 | 250–267 ms | 搬運末段開爪 | 9/9 |

![原位三顆積木在閉爪、接觸及放開前後的夾爪中心速度](flow.png)

flow 在閉爪後 100–117 ms 開始持續雙指接觸，183–200 ms 完成六幀確認。確認至開爪前，最大相對位移 0.27–0.36 mm。開爪後 33 ms 兩指皆脫離。從閉爪前 0.1 s 到脫離，每組最低實測 TCP 速度為 6.47–6.91 mm/s。這些時間是觀測值，軌跡事先指定開爪時刻，不能當成教師提速幅度或固定等待門檻。

另 27 次測試改變掃動速度和抬升時機。固定 −2 mm 時，提前 300 ms 抬升的 miss 組 0/3 建立持續夾持，同位置 stop 和 all 各 3/3 通過。原位 rush 和 both 各有一次藍色積木入盒後仍在動。所有條件見 [CASES 與 physical_trials](../../../scripts/diagnostics/continuous_motion/signals.py)。

## 只保留八維動作會怎樣？

**官方介面**為七軸絕對目標角（rad）加夾爪命令（+1 開、−1 閉）。[公開評測](../../../eval/toy_blocks_collection_eval.py)看同一步三顆根節點是否在盒內。本組另看釋放、穩定度和接觸。

**本組前測**沿用 flow，固定起點，每組九個條件配對。A 的七軸速度目標為 `clip(v_ref + 3 M (v_ref − v_actual), −2, 2)`，M 取手臂慣量子矩陣。B、C 只送八維，實測額外速度目標全為零。C 把 A 每步執行後的實測關節角當同索引的下一個控制目標，只用來檢驗替換欄位的影響。

| 測試 | 通過 | 抬高 5 mm | 相對 A 的 TCP 距離 P95 | 七軸 RMSE |
|---|---:|---:|---:|---:|
| A 目標角＋速度回授 | 9/9 | 250 ms | 基準 | 基準 |
| B 原目標角 | 9/9 | 383 ms | 43.32 mm | 0.85° |
| C 實測角代替目標角 | 9/9 | 433 ms | 55.60 mm | 1.10° |

各列取九次中位數。TCP 距離按相同時間步計算，包含時間落後造成的偏差。**保留真正下發的目標角作為 action，將實測角存為 state。** 兩者都入盒，無法據此宣稱八維重播等效。

### 命令時序與更新頻率

[彙總](summary.csv) · [逐次明細](trials.csv)。共 27 筆基準、225 筆時序、1,080 筆角度測試，含重複 A、B 對照。這 1,332 筆來自同九組配置，各輪非獨立抽樣。

以 B 為基礎，延後整段八維（lag）、只延後手臂（arm）、提前或延後夾爪（jaw，負值為提前）各 1、2、3、6、12 步。端點複製首末值，所有組別各 9/9 通過。整段延後 12 步時相對 A 的 TCP 距離 P95 中位數達 91.73 mm。這是預錄序列平移，**不能推論學生能容忍 200 ms 的推論延遲**。

物理維持 60 Hz，rate 組每隔 2、3、4 步才取新命令，其間沿用前值。各組仍為 9/9，速度變化卻更劇烈。

| 命令頻率 | 144 次更新中重複的步數 | 七軸命令最大單步差的二範數 | 實測加速度 RMS（rad/s²） | 累積 Jerk（rad/s²） |
|---|---:|---:|---:|---:|
| 60 Hz | 0 | 0.83° | 0.92 | 23.90 |
| 30 Hz | 72 | 1.67° | 2.25 | 474.23 |
| 20 Hz | 96 | 2.49° | 3.09 | 510.27 |
| 15 Hz | 108 | 3.31° | 3.74 | 521.60 |

以上為中位數。固定取基準閉爪至開爪（第 54–198 步，從 0 編號）。實測七軸速度一階差分求加速度，二階中央差分除以 Δt² 求 Jerk，逐步取七軸均方根再乘 Δt 加總。未濾波，保留接觸瞬間，對階梯命令敏感，僅用於同條件診斷，T039 尚未定案。

### 角度偏差在哪裡造成失敗？

每檔對單軸加正負固定偏差（7 × 2 × 9），另測七軸交錯正負的線性漂移（從首步到開爪，之後維持）、6 Hz 正弦擾動及各軸高斯雜訊。雜訊欄的角度為標準差，各條件共用亂數種子 39。

| 角度 | 單軸 | 雙向漂移 | 正弦 | 雜訊 |
|---|---:|---:|---:|---:|
| 0.05°、0.1°、0.25° 各檔 | 126/126 | 18/18 | 9/9 | 9/9 |
| 0.5° | 125/126 | 18/18 | 9/9 | 9/9 |
| 1° | 126/126 | 17/18 | 9/9 | 9/9 |
| 2° | 109/126 | 17/18 | 9/9 | 9/9 |

- J2 +0.5°、藍色 −2 mm 已夾住並入盒，末段位移範圍 2.68 mm 超標。通過數沒有單調下降，無法訂出一個通用角度容差。
- 2° 單軸共 17 次未通過。J2 −2° 綠、藍各三次及 J4 +2° 藍三次未建立或未維持夾持。J1、J3 各 +2° 時，綠色各三次有手臂碰盒。另有 J3 +2° 藍一次未放穩及 J6 +2° 綠一次夾持偏移過大。
- 漂移兩次失敗分別為負向 1° 藍色 −2 mm 未放穩、正向 2° 綠色 +2 mm 失去夾持。正弦與雜訊使用固定波形或樣本，仍應讀取軌跡誤差與流暢度。

## 交給教師與 IL 端的驗收建議

1. 教師可嘗試在夾持建立期間逐步抬升、抬升中轉入搬運、抵達盒口時提前協調放手。保留抓空、滑移、碰盒、落盒未穩和退出碰撞等失敗案例。比較同一批位置的三顆任務成功率、實際完成時間與流暢度，讓實測決定是否等待。
2. 先小批錄製，另記控制器版本、驅動參數、額外速度目標及首筆有效動作之前的狀態。核對原始八維命令和 LeRobot 回讀，對齊 reset 後略過的步驟與觀測時序。
3. 正式重播只送回讀八維，不使用物件真值、教師修正或額外速度目標。事先約定容差，逐步比對關節、手掌位姿、指距、接觸、滑移與放手，附首次分歧步。另報公開三顆同時入盒與釋放後穩定結果。無法重現的資料先隔離。學生自主 Rollout 另測，這次前測不放行批量蒐集。

## 量測口徑與限制

- 本機 Isaac Sim 5.1.0、Isaac Lab `4df6560`、LeIsaac `24d3bcd`、RTX 5070 Ti Laptop GPU。場景 `HCIS-ToyBlocksCollection-BridgeCompound-SingleArm-v0`，綠色橋形八段碰撞。種子 17，60 Hz，手臂剛度/阻尼 80/4、手指 2000/100。關閉相機、錄製及自動成功與逾時終止，保留動態物件。
- 綠、藍、紅初始 XY 依序為 (3.227, 0.902)、(3.414, 0.751)、(3.518, 0.852) m。取先前 GraspGen 抓姿編號 10、81、10 的逆運動學節點。固定樣條節點存於 `reference.json` 和 `control_knots.json`。場景穩定 44 步，直接初始化到張開夾爪的抓取附近，再跑 0.9 s 才送基準閉爪命令。八維測試中各目標初始根節點與同場 A 的距離均小於 0.015 mm。
- `first6` 要求雙指對目標各大於 0.1 N 連續六幀。`dual_ms` 是這六幀的起點，`loss_ms` 是開爪後首次雙指都低於或等於門檻的時間。接觸時刻用命令下發到步後狀態計時，解析度 16.7 ms。TCP 取手掌局部 +Z 103.4 mm，積木中心與方向用 `T_R_O` 從根節點換算。空格代表未觀測到事件或無法定義。
- `stable` 從第六幀到開爪前，雙指接觸占比至少 95%，開爪前一幀仍接觸，積木相對手掌位移不超過 5 mm、旋轉不超過 10°，閉爪後 1.7 s 至開爪前維持抬高至少 90 mm。
- `passed` 另要求末 60 幀雙指離開目標、末 30 幀目標根節點連續位於當下盒座標的公開範圍內，積木中心各軸峰對峰值的二範數不超過 2 mm。全段各機械臂連桿對盒或其他積木的接觸力均不得超過 0.1 N。未量桌面、牆面或自碰撞，也未涵蓋退出盒口的完整路徑。上述附加門檻僅供此實驗使用。

## 如何重跑

在已能執行本專案的 Isaac Sim 5.1.0 Python 環境，從倉庫根目錄執行。使用本機已安裝的 LeIsaac 或虛擬環境根目錄下的 `leisaac/source/leisaac`。若 Isaac Lab 位於其他目錄，在 run.py 加上 `--lab <IsaacLab 根目錄>`。使用全新輸出目錄，原始 NPZ 留在本機。

```powershell
$scriptDir = 'scripts/diagnostics/continuous_motion'
$out = 'outputs/issue4-motion'
foreach ($suite in 'physics','baseline','timing','errors') {
    python "$scriptDir/run.py" "$out/$suite" --suite $suite
    if ($LASTEXITCODE -ne 0 -or !(Test-Path "$out/$suite/complete.txt")) { throw $suite }
}
python "$scriptDir/measure.py" "$out/report" --physics "$out/physics" --baseline "$out/baseline" --timing "$out/timing" --errors "$out/errors"
python -m unittest discover -s tests -p 'test_continuous_motion.py'
```

[run.py](../../../scripts/diagnostics/continuous_motion/run.py) 使用單環境跑抓放、九環境跑基準與時序、54 環境分六組跑誤差。新版每批在 `manifest.json` 記下啟動目錄、腳本工作樹、Git HEAD、工作樹狀態、Python 和已載入模組的 `__file__`。缺值表示未取得，交接前請隱去本機私人路徑。

[measure.py](../../../scripts/diagnostics/continuous_motion/measure.py) 對八維介面測試核對命令、驅動位置及速度目標，產生 `trials.csv` 和 `summary.csv`。彙總以 suite 和 case 分組，逐次檔的 lane 指平行測試組，dx_mm 是目標積木相對原位的 X 位移。單獨使用 `--physics` 只重算該批的 `physics.csv`。GPU 或環境版本不同可能使接觸結果改變。

### 兩批物理測試的執行紀錄

本組於 2026-12-26（臺灣時間）以 `W/sim51/Scripts/python.exe -B -X utf8` 啟動兩批。`W/` 代表本機工作目錄的共同上層。批次時間取自 Isaac Lab 日誌，HEAD 由當時的 Git 輸出及 reflog 核對。兩個 HEAD 的 `packages/simulator` Git 目錄物件相同（`73607cb`）。

| 當時紀錄 | 原始批次 | 整合腳本重跑 |
|---|---|---|
| 批次與時間 | `grip-test` 11:02（30 次）、`grip-offset` 11:04（15 次）、`grip-flow` 11:05（9 次） | `check-physics` 11:32（54 次） |
| 工作樹、HEAD 和狀態 | `W/gt35-camera`，`97743cc`。跑完時 `git status -sb` 乾淨。啟動腳本 `W/t039-trajectory/grip_sim.py` 在工作樹外 | `W/issue4-continuous`，`1309d60`。執行中 `git status --short -uall` 顯示實驗腳本、測試及報告檔未追蹤，稍後才提交為 `43b6b4c` |
| simulator、Isaac Lab 的來源 | 腳本指定 `W/gt35-camera/packages/simulator/src`、`W/repo/dependencies/IsaacLab/source/isaaclab`。日誌確認載入該工作樹的 `BridgeCompound.usda` 及該 Isaac Lab 的 `isaaclab.python.headless.kit`，**未記錄兩個 Python 模組的實際 `__file__`** | `START` 行直接記錄 `W/issue4-continuous/packages/simulator/src/simulator/__init__.py`、`W/repo/dependencies/IsaacLab/source/isaaclab/isaaclab/__init__.py`，並核對了 Python 執行檔 |

**新增執行紀錄的驗證。** 另以 `8425784` 加上本次修改，在 Windows、Isaac Sim 5.1.0 執行 `--suite baseline`。確認 `manifest.json` 保存當下的 Git HEAD、未提交檔案清單、Python，以及 simulator、Isaac Lab、LeIsaac 與 signals 的實際模組路徑。27 筆逐次結果及 3 列彙總與既有 baseline CSV 相符。這批單獨驗證紀錄功能，無法回補歷史批次缺少的載入路徑。

### 從兩批原始軌跡逐步核對

登入有儲存庫讀取權限的 GitHub 帳號，從[預發行附件](https://github.com/WildPig2077/physical-ai26-course-project/releases/tag/continuous-motion-43b6b4c)下載 [continuous-motion-physics-43b6b4c.zip](https://github.com/WildPig2077/physical-ai26-course-project/releases/download/continuous-motion-43b6b4c/continuous-motion-physics-43b6b4c.zip)。壓縮檔內有 `original/`、`rerun/` 各 54 份原始 NPZ，以及四份原始批次設定。最上層 `manifest.json` 附執行命令、日誌節錄、工作樹紀錄及逐檔 SHA-256。將 ZIP 放入儲存庫的 `outputs/review-40/`，從根目錄使用裝有 NumPy 的 Python 依下列 PowerShell 指令重算，不需啟動 Isaac Sim。

```powershell
$zip = 'outputs/review-40/continuous-motion-physics-43b6b4c.zip'
$dir = 'outputs/issue4-physics-check'
$sha = '15761d5a6a5e1d5ff573cd73babe2900633c6762a0f013f29df0defa205982fb'
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $zip).Hash -ne $sha) { throw 'ZIP checksum' }
if (Test-Path -LiteralPath $dir) { throw 'Choose an empty output path' }
python -m zipfile -e $zip $dir
if ($LASTEXITCODE -ne 0) { throw 'ZIP extraction' }
python scripts/diagnostics/continuous_motion/measure.py "$dir/report" --physics "$dir/original" --physics-rerun "$dir/rerun"
if ($LASTEXITCODE -ne 0) { throw 'Physics comparison' }
```

按 [physical_trials](../../../scripts/diagnostics/continuous_motion/signals.py) 的 case、block、dx_mm 配對。程式檢查 60 Hz 時間軸與每步七軸位置命令 `cmd[:, :7]`，不重採樣。缺檔、時間不符、命令不同會停止並標示案例。原始批次僅存七軸位置命令，夾爪依原腳本閉爪區間推回（flow 為 0 至 2.4 秒，其餘至 4.95 秒，皆不含終點），與重跑的第八維核對。原始 `vel` 是參考速度，無法直接比對兩批實際下發的速度回授。

**本組重算結果。** `report/` 產生 [physics.csv](physics.csv)、[physics-rerun.csv](physics-rerun.csv) 和逐對的 `physics-comparison.csv`。22,923 步七軸位置命令全相同，54 對判定逐一一致（各 49 通過、5 未通過）。兩批實測角 `q[:, :7]` 對同一步、同一手臂關節取絕對差，再取全部案例最大值，為 **0.0006249696 rad**（約 0.000625 rad）。峰值在綠色 stop、X −2 mm、第 62 步（從 0 起）、J5。部分接觸與落盒數值有微小差異。分母仍為 54，前面的圖表引用原始測試。
