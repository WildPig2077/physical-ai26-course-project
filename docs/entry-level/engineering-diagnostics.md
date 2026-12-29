# A 工程對齊前測｜T015–T018

**結論**　T015 結尾判定與保存、T016 控制對齊已通過分項驗收。跨回合首步分歧只在碰牆組重現，由 T018 續追。J2 初角 −35° 在重設和掃掠都碰牆，不能採用。正式錄製與評估尚未放行。

除另標版本的複核外，以下模擬實測來自 2026-12-27 的 `main` 基準 `5b4eee9`、Isaac Sim 5.1.0、Isaac Lab `4df6560`、LeRobot 0.4.4、Windows D3D12、單張 RTX 5070 Ti Laptop。此 PR 未修改教師、錄製程式、[公開評測](../../eval/toy_blocks_collection_eval.py)、原資產或共用參數。

## 整合範圍與放行條件

[PR #44](https://github.com/WildPig2077/physical-ai26-course-project/pull/44) 已合入 `main` 的 `289cbfc`。[T014 錄製指南](../data_collection.md)提供追蹤、對帳、復原和索引反查方式。[T013 實測](attempt-tracking-validation.md)涵蓋 Windows D3D12、狀態機、雙環境、雙相機及新建 LeRobot v3 資料集。原資料集續錄、其他 Recorder 及長回合教師錄製仍待驗證。

依 [T005](validation-matrix.md#3-us2-定位工程差異選定自主任務版本t015-至-t022)，以下列出整合版的驗收進度。

| 項目 | 目前判讀 | 驗收依據或待辦 |
|---|---|---|
| T015 保存 | 通過 | [整合版兩批對帳](toy-blocks-success.md)確認結尾、寫入索引與影格數 |
| T016 控制 | 已驗收。控制生效值一致，無接觸組無分歧 | 採用配置若出現無接觸超差或控制值不同，回查 T016 |
| T017 時序 | 重設首幀殘影未通過，物件欄位取自步後 | 重驗首幀及首筆保存。#35 投影與 T024 回讀須核對來源拍攝步、外參和物件姿態時點 |
| T018 接觸 | 官方初角觸牆並出現跨回合分歧，−35° 候選未通過 | 保留實牆，重驗起步穩定性、雙相機首幀及移動全程的連桿接觸 |

## 離線整合回歸（2026-12-27）

先將 `289cbfc` 合入 `e066177`，在 `27c0714` 通過 250 + 3 + 6 = 259 項及 5 項子測試。再合入含 #47 的 `main`（`637ad34`），在 `4931c11` 重跑同一範圍，通過 258 + 3 + 6 = **267 項及 5 項子測試**。兩輪均無跳過，結果分開計算。使用 Windows、Python 3.11、LeRobot 0.4.4 與 Isaac Lab `4df6560`。下列為第二輪命令，第一輪影片測試使用預設輸出擷取。

```powershell
python -m pytest -q tests --ignore=tests/test_episode_buffers.py --ignore=tests/test_bridge_collision.py -rs
python -m pytest -q -s tests/test_episode_buffers.py -rs
# 切換到安裝 usd-core 的環境
python -m pytest -q tests/test_bridge_collision.py -rs
```

- 在 `4931c11` 對 #44 的九批原始測例逐批執行 `python scripts/analysis/summarize_attempts.py <批次目錄> --verify-first-frame`。九批均退出 0。合計 26 次嘗試、10 次結尾成功、7 次確認寫入、0 次採用。保留原始品質狀態。
- [A 證據包](https://github.com/WildPig2077/physical-ai26-course-project/releases/tag/a-diagnostics-e066177)清單 130 個檔案與還原的四份 RGB 雜湊相符。依包內 README 執行 T015 回讀、T017 兩種頻率的 `compare` 和 `validate.py`。兩輪的時序 CSV、JSON 逐檔一致，T016 六組比較和 T018 二十個案例的檢查均通過。這表示能從舊資料重現已知問題，T017、T018 仍阻擋放行。
- 上述離線回歸未啟動 Isaac Sim。下列 T015、T016 另列合併後的實測。

## T015　結尾判定和實際保存

[完整條件與證據](toy-blocks-success.md)涵蓋六面、壓線、旋轉及逐顆出界。在 `3aa7b9e` 的原版與八段橋形兩批受控擺位中，三個判定來源合計 0/360 筆分歧。12 次結尾有 4 次達標，4 段均寫入且各讀回 25 列。此項僅驗幾何及寫入。

## T016　相同動作進入模擬器後，兩側反應是否一致？

[全場對照](../../scripts/diagnostics/toy_blocks_control_alignment.py)固定積木與盒位、指令、光照、seed 17，依[錄製任務](../../packages/simulator/src/simulator/tasks/toy_blocks_collection/toy_blocks_collection_env_cfg.py)及公開評測各建單環境，每物理步 1/60 s。送入相同七軸絕對角與開閉命令，不執行 IK、教師決策或學生推論。這兩條診斷路徑無法替代整合版錄製與實際 Rollout。

- 共用設定讀回七軸阻尼各 4、雙指各 100。[歷史覆寫](damping-replay.md)對照僅在 demo 端模擬九軸全設 10。初始化、重設、首命令、雙指同時對同一積木有非零法向力、再重設分別存值。空載沒有抓取階段。
- 共用組兩端的阻尼、剛性、力矩或推力上限及速度上限均一致。每步核對七軸目標與雙指 0.04 / 0 m，排除重設後尚未送命令的第 0 步目標。下表取所有步與七個旋轉軸的最大絕對差，不含雙指，不設事後容差。

| 本組固定條件 | 共用組角度差（rad）／速度差（rad/s） | 舊覆寫相對共用 Rollout（同單位） | 限制 |
|---|---:|---:|---|
| J2 −26° 空載 60 步 | 0 / 0 | 0.010063 / 0.046078 | 兩端連桿淨接觸力峰值 0 N，僅用於隔離控制 |
| 官方初角帶物 420 步 | 0 / 0 | 0.085272 / 0.711378 | 第 351 步閉爪，第 356 步雙指接觸。起步碰牆，差異包含接觸效應 |

依[隔離測台指令](damping-replay.md)重跑 `native_0`、`aligned_0`，含逐軸階躍、週期運動及 60 步抓取等 16 段命令，各四個位置，64 / 64 組配對軌跡一致。這批測台用標準方塊及原版橋形，不含八段模型。

另試 J2 −35° 空載 60 步，共用組首步已有 19.317 N，依 T005 排除。帶物只借用 #6 歷史命令和三顆起點，這次用原版橋形。第 356 步只代表接觸建立，未驗證搬運成功。

<a id="t016-cross-reset"></a>

### 跨回合複測與 T016 驗收（2026-12-28）

**控制對齊通過。** [PR #16](https://github.com/WildPig2077/physical-ai26-course-project/pull/16) 與 [PR #48](https://github.com/WildPig2077/physical-ai26-course-project/pull/48) 的固定命令、空載與帶物對照已在 `3aa7b9e` 複核。上表 420 步為原版橋形。這次另以八段橋形重現 [#19 的起步分歧](https://github.com/WildPig2077/physical-ai26-course-project/issues/19#issuecomment-8109821846)，只驗證跨回合重設與共同動作區間，未重測抓取。

本組在 Isaac Sim 5.1.0、60 Hz、seed 17 下啟動 12 個獨立程序。固定前六輪歷程、八維命令及擺位，依環境與回合配對。每對只比到該環境首次終止、重設前。七組共 162 對、1,656 個共同環境步。各步實際目標、阻尼、剛性、力矩或推力上限及速度上限均一致。

| 本組對照條件 | 起始 J2 | 首步雙方碰牆／配對 | 首步關節角分歧／配對 | 最大首步角差（rad） |
|---|---:|---:|---:|---:|
| 官方初角、實牆 | −45° | 18/18 | 9/18 | 0.033595（J3） |
| 官方初角、僅診斷時關閉牆碰撞 | −45° | 0/18 | 0/18 | 0 |
| 保留實牆、只調起始 J2 | −0.45 rad | 0/18 | 0/18 | 0 |

上表三組均沿用錄製側手動、Rollout 達標自動重設，各 120 個共同環境步。分母為配對數，重複試次不用來估計任務成功率。實牆下 9 對分歧均伴隨第三連桿對 New46、New47 的反力分配差異。其餘 9 對也碰牆，但沒有分歧。另四組兩端皆手動重設，官方初角實牆組仍有 18/36 對分歧。所有無接觸組在共同區間內七軸與雙指的位置、速度差均為零。

**T018 續驗 [#19](https://github.com/WildPig2077/physical-ai26-course-project/issues/19)。** 關閉碰撞與 −0.45 rad 都只用來隔離原因。保留實牆，分開驗證重設穿透、首步偏移、起步穩定性、雙相機首幀及移動新增接觸。T020 記錄採用配置，T022 依 [T005](validation-matrix.md) 回歸受影響的空載與帶物重播。若無接觸仍超差或生效值不一致，回查 T016。

[七組原始證據與複算程式](https://github.com/WildPig2077/physical-ai26-course-project/releases/tag/t016-cross-reset-3aa7b9e) · [分組 CSV](https://github.com/WildPig2077/physical-ai26-course-project/releases/download/t016-cross-reset-3aa7b9e/checks.csv) · [首步對照圖](https://github.com/WildPig2077/physical-ai26-course-project/releases/download/t016-cross-reset-3aa7b9e/comparison.png)

## T017　相機、狀態和保存列如何對時？

[採集](../../scripts/diagnostics/toy_blocks_observation_timing.py)以固定八維命令移動、停住、閉爪再開爪，沿用兩端原重設行為。錄製端額外渲染 0 次，Rollout 端 5 次。診斷用 J2 −26°，每回合 120 步，綠橋 X 依序為 3.15、3.42、3.15 m。強制匯出的三段影像只供核對，禁止混入訓練或當作成功。

[離線比對](../../scripts/diagnostics/toy_blocks_observation_timing_compare.py)依感測器序號和時間戳辨識更新。步號從 1 起算，影格列從 0 起算。`steps.csv` 的 `update_step` 是當次步前觀測所用的相機更新步，位置為環境局部 m，四元數為 ROS 相機軸的 wxyz。單環境原點為零。腕部外參隨相機更新取樣，重複使用畫面時沿用原外參。感測器更新不保證此幀已呈現新場景。

每種頻率各跑錄製和 Rollout 一次，每端 3 × 120 = 360 步。每回合前五步不保存，故每組回讀 3 × 115 = 345 列，兩路各 345 幀。逐列核對步前九維狀態、當步命令、編碼前雙 RGB，以及**步後**的三顆位置。物件欄位若直接配步前影像會差一步。影片另解碼與原影像逐像素比較，AV1 為有損編碼。

| 相機設定，物理與控制均為 60 Hz | 每端每台沿用上次取樣的步數 | 錄製端換位後仍見舊場景 | 首筆保存列對應的相機更新步 | Rollout 首步 |
|---|---:|---|---:|---|
| 官方 30 Hz | 180 / 360 | 第 1、2 步 | 5 | 已換位 |
| 本組 60 Hz 對照 | 0 / 360 | 第 1 步 | 6 | 已換位 |

兩次換位後分別比較上回最後一張步前影像與本回第 10 步影像的 RGB 平均絕對差，並核對前視綠橋位置。例：第二回合前視綠橋由約 402 px 移至 258 px，錄製首步仍約 402 px，兩種頻率寫入的第 6 步都約 258 px。時鐘與首幀內容須分開判斷。**60 Hz 仍有首步殘影**，本次兩種頻率均未見殘影寫入資料集。

同頻率跨端的命令、實測關節位置、相機時間戳與紀錄外參逐值一致。初始物件位姿相同，步進後位置分量最大差約 2.15 × 10⁻⁶ m。首步未量到連桿淨接觸力，全程未量到對積木的接觸力。閉爪期間雙指有方向相反的淨力，每端每組 18 / 360 步。當前證據可核對取樣時序，尚未證明渲染內容與每筆外參的投影完全一致。

<a id="t017-fxaa"></a>

### T017 補測｜雙端重繪與跨回合殘影

**本組建議錄製與自主 Rollout 全程使用 FXAA，重設時額外重繪 1 次，雙相機各 60 Hz，第 1 步起取像。** 重繪不推進物理。沿用[先前 D 組](https://github.com/WildPig2077/physical-ai26-course-project/issues/17#issuecomment-8122667013)的更新頻率及首列規則，取代 DLSS Balanced 額外重繪 5 次的候選。上方原始重設對照及[官方錄製指南](../data_collection.md#L244-L251)保留，公開評測沿用原版。此為工程提案，尚未套用至正式錄製。

在 [3aa7b9e](https://github.com/WildPig2077/physical-ai26-course-project/commit/3aa7b9ebb6affdefb9faf2a10d2a9df338c82a76) 以 Isaac Sim 5.1.0、Windows D3D12、單環境、種子 17、固定照明及診斷初角 J2 −26° 執行。兩套設定 × 錄製與 Rollout × 16 回合 × 120 步，共 64 回合、7,680 步。物理、控制及兩路 640 × 480 RGB 均為 60 Hz。固定命令空夾，無教師或學生決策。32 回合強制匯出，訓練採用 0 筆。

| 本機實測，固定測例，非驗收門檻 | DLSS ×5 | FXAA ×1 |
|---|---:|---:|
| 前視舊輪廓額外差，錄製／Rollout／解碼（0–255 色階） | 2.451／3.686／2.059 | 0.079／0.070／0.043 |
| 移動中腕部藍柱形心 GT 誤差 P95，錄製／Rollout（px） | 0.601／0.640 | 0.343／0.343 |
| 前視夾指水平位移差 P95，錄製／Rollout（px） | 0.180／0.186 | 0.238／0.248 |
| 每步 `env.step`，錄製／Rollout（ms） | 59.51／28.00 | 55.76／26.19 |
| 每次重設扣除匯出，錄製／Rollout（ms） | 255.77／81.93 | 56.07／35.33 |
| 16 回合雙路 AV1 合計（MiB） | 14.96 | 17.68 |

- **換場。** 上回合藍柱位置 A、B 依序 AB、BA、BA、AB，各接相同新場景，每端每配置共 4 對。取舊藍柱兩位置邊界內外各 2 px 的聯集，跨歷程 RGB 平均絕對差減同歷程重複差。DLSS 前視可重現舊藍柱輪廓，FXAA 下難以辨認。
- **移動。** 第 11–30 步每端每配置共 320 幀。以分割形心與拍攝當下視覺網格投影形心的距離衡量定位。夾指另比暗色中心和指基投影的逐步水平位移。FXAA 腕部定位誤差較低，夾指細邊較易跳動。原暗色門檻法把閉爪提早判讀一幀，錄製 7/16、Rollout 8/16。核對實際指距、指基投影和暗色加權中心，兩端各 16/16 均在命令下一幀才縮短。
- **時序。** 四組相機更新、拍攝外參、步前關節、命令與步號相符。回讀 32 × 120 = 3,840 列、兩路共 7,680 張 AV1 影格，時間核對通過。錄製與 Rollout 的步後物件位姿最大差 0.0552 mm、0.148°，各自取拍攝當步的步前物件與相機位姿核對 #35。不可直接套用同列步後的 `object_position`。
- **成本。** 同編號熱機回合配對，同一端任一設定於步進期間顯存抽樣達 9,000 MiB 就排除該對回合。錄製 10 對、Rollout 15 對。每步先取回合平均，再與重設分別取中位數。FXAA 錄製冷啟動首回合實際繪製 5 次，後續 15 回合及 Rollout 均為 1 次。重設耗時下降，影片容量增加約 18.2%。GPU 有其他負載，無法據此保證正式吞吐率。兩套配置一起改變抗鋸齒與重繪次數，無法拆分個別貢獻。

**腕部亮度仍有微弱殘留。** 排除積木及周圍 5 px 後，FXAA 腕部桌面在兩端各 4 對皆隨舊擺位明暗變化，第 10 幀仍可量到。以兩次「影像形心減當步 GT 投影形心」向量之差的長度量化配對差。腕部藍柱首幀最大值為錄製 0.0168 px、Rollout 0.0174 px、AV1 0.335 px。前 10 幀腕部跨歷程平均定位差減同歷程平均差，兩端原圖均小於 0.001 px，AV1 為 0.027 px。計入前視三顆與腕部藍柱後，每種來源 4 對 × 10 幀 × 4 個投影，單筆最大值依序為 0.115、0.123、0.950 px。最後一筆來自前視紅積木第 7 幀。結果包含渲染、分割及影片壓縮影響，無法全歸因於亮度。

**驗收界線。** 固定命令時序診斷完成。依 [T005](validation-matrix.md) 由 T020 記錄配置、定位容差與限制，T021 做必要整合，T022 重驗採用版的首幀、保存列及實際夾持、遮擋與釋放。尚未驗證學生表現，#17 維持開啟，正式蒐集尚未放行。

[主證據包與離線核對程式](https://github.com/WildPig2077/physical-ai26-course-project/releases/download/t017-abcd-3aa7b9e/T017-AA-3aa7b9e.zip) · [四份 T017-RGB 原圖包](https://github.com/WildPig2077/physical-ai26-course-project/releases/tag/t017-abcd-3aa7b9e) · [SHA-256](https://github.com/WildPig2077/physical-ai26-course-project/releases/download/t017-abcd-3aa7b9e/T017-AA-3aa7b9e.sha256)

## T018　重設和移動時哪些位置碰牆？

[實牆前測](../../scripts/diagnostics/toy_blocks_reset_contact.py)固定底座局部位置 (3.300, 0.350, 0.280) m 與 wxyz (0.707, 0, 0, 0.707)。依 T005 三個高度讀回碰撞表面，底座至後牆、下框、面板沿 −Y 水平距離分別約 200、190、195 mm。重設間隙由 11 個連桿的碰撞凸包對分段牆面取最小 Y 差，負值表示投影重疊。此估計有別於解算器穿透深度，接觸另用 PhysX 的連桿與牆面配對力判斷。

| 本組案例，每端各重複兩次 | 重設投影間隙（mm） | 每次有對牆力的步數／總步數 | 首次接觸步與該配對 +Y 力（N） |
|---|---:|---:|---|
| 官方 J1 0°、J2 −45° | −39.826 | 25 / 30 | 1，91,494 |
| 候選 J1 0°、J2 −35° | −0.903 | 30 / 30 | 1，19.317 |
| 候選 J1 −17°、+17° 各自靜止 | +5.460、+3.982 | 各 0 / 30 | 無 |
| 候選 J1 −17° 掃到 +17° | +5.460 | 21 / 180 | 78，10.509 |

掃掠前後各固定 30 步，中間 120 步用半餘弦改變目標。上述三個接觸案例首次皆為 `panda_link3`。官方初角的瞬間大力發生於重疊解算，不能解讀為真實硬體受力。候選固定 30 步的七軸最大絕對角度偏差為 0.004222 rad、最大絕對角速度為 0.107406 rad/s。各組保存雙相機重設首幀。兩次重複未用來設定正式穩定性容差，接觸一項已不符條件。

## 本機重跑

依[環境說明](../getting_started.md)從專案根目錄執行，先確保該工作樹的 `packages/simulator/src` 在匯入路徑首位。各次使用新目錄。以下為 PowerShell，證據根目錄為 `outputs/entry-level/us2/review`。

```powershell
$r = 'outputs/entry-level/us2/review'
$ctrl = 'scripts/diagnostics/toy_blocks_control_alignment.py'
$cam = 'scripts/diagnostics/toy_blocks_observation_timing.py'
python -m pytest -q tests/test_toy_blocks_success.py tests/test_toy_blocks_control_alignment.py tests/test_toy_blocks_observation_timing.py tests/test_toy_blocks_reset_contact.py
foreach ($side in 'demo','rollout') {
    python $ctrl --side $side --out "$r/t16-free-$side" --steps 60 --empty-j2 -26 --headless
    python scripts/diagnostics/toy_blocks_reset_contact.py --side $side --out "$r/t18-$side" --steps 30 --sweep-steps 120 --repeats 2 --headless --enable_cameras
}
python $ctrl compare "$r/t16-free-demo" "$r/t16-free-rollout"
foreach ($hz in 30,60) {
    foreach ($mode in 'demo','roll','compare') {
        python $cam $mode --output "$r/t17-$hz" --camera-hz $hz
    }
}
```

- T016 將 `--empty-j2 -26` 換為 `--empty-j2 -35` 可重現被排除的空載。帶物改用 `--steps 420 --replay <seed17.npz>`，移除空載選項。舊覆寫在 demo 另加 `--legacy`，另存新目錄，再與同條件 rollout 比對。#6 本機輸入 `seed17.npz` 的 SHA-256 為 `6b2087c68f67ebf4bf81aa08be6368c1588f74e7825c59258957118fd717c6cc`。使用 `actions[:420,0,:]` 和 `start[0]`，未附在 Git。沒有這份輸入時帶物列為缺測。
- T016、T018 查 `summary.json` 與 `trace.jsonl`，T018 另留每次重設的 `*.npy`。T017 兩端各查 `meta.json`、`trace.npz`、`rgb.npy`，比較後讀 `steps.csv`、`summary.json`。單看程序退出碼或重複影像不足以驗收。
- 整合版重測後，連同組員 T019 三顆入盒後的支撐與接觸證據交 T020 彙整。T021 僅修正已定位的問題，T022 重跑失敗案例和受影響場景。T022 與 [T040](https://github.com/WildPig2077/physical-ai26-course-project/pull/45) 均通過後才進 T023 小批交接。
