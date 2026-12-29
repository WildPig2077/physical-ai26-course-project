# T019｜積木整臂接觸對照

T019 依 [T005 驗收矩陣](validation-matrix.md#3-us2-定位工程差異選定自主任務版本t015-至-t022)，比較原版 `HCIS-ToyBlocksCollection-SingleArm-v0` 與 `HCIS-ToyBlocksCollection-BridgeCompound-SingleArm-v0`。兩版共用初態及七軸絕對目標角與夾爪命令。原版任務和公開評測檔維持既有設定。診斷停用自動結束與 Recorder，以觀察放手後的動作。

| 本組測項 | 來源與固定值 | 驗證方式 |
|---|---|---|
| 開口及支撐幾何 | [既有四組夾具案例](bridge-collision.md)，`through`、`void`、`center`、`spine` | 檢查探針、指尖或其他積木是否在可見實體表面受支撐 |
| 整臂單顆抓放 | 選用 [PR #40](https://github.com/WildPig2077/physical-ai26-course-project/pull/40) 的 `grip-flow` 固定軌跡，60 Hz，預設綠塊及 seed 17。七軸用 rad，夾爪 +1 開、−1 閉 | 回放同一份命令和實際初態，逐步比對指尖接觸、搬運滑落、釋放及入盒後位置 |
| 三顆正常入盒後的接觸與支撐 | 同一回合正常完成三顆入盒，物理及命令版本須固定 | 檢查放手後各顆與盒底、盒壁及其他積木實際發生的接觸與支撐。三顆各自落在盒底時記錄未發生積木間接觸，不另設計堆疊動作。單顆試跑未驗證此項 |

凹槽等關鍵情境先對照既有四組測台證據，仍有缺口再以固定擺位補測。這是本組針對 [#3](https://github.com/WildPig2077/physical-ai26-course-project/issues/3) 虛假支撐問題的工程檢查。課程公開成功判定仍依[原版評測](../../eval/toy_blocks_collection_eval.py)，不以接觸對或本次單顆入盒代替三顆達標。

## 本機開始

工作樹根目錄先記 `git rev-parse HEAD`、`git status -sb`。正式批次依 [T003](experiment-log-template.md) 保存命令、兩版資產與執行環境。固定命令直接從已合併的 PR #40 讀取。

Windows 使用已安裝 Isaac Sim／Isaac Lab 的 Python。若工作樹在 WSL，先把該版本的 `scripts` 與 `packages` 複製至新的 Windows 本機目錄，再於該目錄開 PowerShell。以下以本機既有的 `C:\physical-ai26-sim\.venv-sim` 為例。首次使用環境的條件見 [Windows 環境盤點](execution-readiness.md)。

```powershell
$python = 'C:\physical-ai26-sim\.venv-sim\Scripts\python.exe'
$env:PYTHONPATH = (Join-Path $PWD 'packages\simulator\src')
$entry = 'scripts/diagnostics/toy_blocks_manipulation_contact.py'
$run = 'outputs/entry-level/t019-green-01'
$kit = '--kit_args=--/app/vulkan=false --d3d12 --/renderer/multiGpu/enabled=false'

& $python $entry capture --headless --output "$run/capture" $kit
& $python $entry replay --variant original --enable_cameras --commands "$run/capture/commands.json" --output "$run/original" $kit
& $python $entry replay --variant compound --enable_cameras --commands "$run/capture/commands.json" --output "$run/compound" $kit
& $python $entry compare "$run/original" "$run/compound"
```

兩條 `replay` 會開啟 Isaac Sim 視窗並自動執行。各自加 `--headless` 可在背景錄製雙相機。Linux 從本機 [模擬器環境](../getting_started.md)執行同一 Python 腳本，移除 Windows 專用的 `$kit` 參數。每次使用新的輸出目錄。切換 `capture --block` 可準備其他單顆對照。

## 回查結果

- `metadata.json` 保存執行來源、初態、命令雜湊，以及三顆積木與盒子的碰撞幾何、實際質量、質心、慣性、接觸材質與偏移。質量以 kg、慣性以 kg·m²、距離以 m 表示。
- `steps.jsonl` 每列對應一步，保存實際關節、手掌與指尖位姿、物體位姿、接觸對與接觸點。接觸點為世界 XYZ（m），法向力為 N。追蹤接觸對含兩指、積木與箱體。雙視角在階段切換與每 60 步保存，可用 `--image-every 1` 逐步存圖以回查首個分歧。
- `compare` 先核對兩版命令雜湊及逐步命令，再定位最早的接觸對差異、入盒幾何差異，以及首個超過 1 mm 的積木位移差。1 mm 供回查步號，正式判讀須核對接觸位置與可見幾何。

夾持未成立時，該次後續搬運與釋放應記為未驗證。盒內根節點判定只供定位時序。T019 的物理驗收還要確認真實支撐面，並由 T020 彙整兩版差異。

## 單顆綠塊試跑結果

以 `c219115` 加上本工作樹診斷程式，在 Windows 的 Isaac Sim 5.1.0／DirectX 12 跑原版與八段版。實測初態、命令檔雜湊與 297 筆逐步命令均一致。

首批回放實際另帶 `--headless --enable_cameras --image-every 20`，每版保存 18 組前視與腕部影格（每路 18 張，共 36 張 PNG）。保存步號為 1、20、40、55、60、80、100、120、140、160、180、199、200、220、240、260、280、297，已回查 `steps.jsonl` 與本機 `log.md`。上方範例省略 `--image-every` 時採程式預設 60 步，同一路徑只保存 8 組（1、55、60、120、180、199、240、297），與首批設定不同。

起始綠塊根節點 XYZ 約為 (3.2270, 0.9020, 0.3943) m，盒子約為 (3.0000, 0.8000, 0.3635) m。本診斷只開一個環境，世界座標與環境局部座標一致。

| 實測項目 | 原版 | BridgeCompound |
|---|---:|---:|
| 綠塊碰撞形狀數（個） | 1 | 8 |
| 綠塊實際質量（kg） | 0.100 | 0.100 |
| 首次記錄雙指接觸對（步，當步兩指法向力皆為 0 N） | 59 | 59 |
| 雙指同時有非零法向力（步，含首末步） | 60–199 | 60–199 |
| 有雙指接觸對但兩指法向力皆為 0 N（步） | 59、200–202 | 59、200–202 |
| 綠塊根節點進盒且持續到末步（起始步） | 206 | 206 |
| 綠塊首度接觸盒子（步） | 209 | 209 |

綠塊的世界位置差首次超過 1 mm 是放手後第 208 步，差 1.076 mm。此次試跑確認同一命令下兩版都能把綠塊搬進盒內，兩版雙指接觸對均出現在第 59–202 步；受力區間依各步 `contacts.green_block` 中兩指各自的 `normal_force_N` 至少一個接觸點非零判定。接觸對存在不等於已受力或穩定夾持，仍須配合滑落與接觸位置判讀。凹槽與實際支撐位置仍需回看接觸點及同步影格，另須完成同一回合三顆正常入盒後的實際接觸與支撐，以及 PR #44 合併後的整合版重跑。本機證據在 `outputs/entry-level/t019-green-01/log.md`。56 項離線測試及 5 項子測試通過，涵蓋固定軌跡、旋轉盒及 T039。


兩版綠塊讀回的靜摩擦、動摩擦與恢復係數皆為 0.5、0.5、0。資產局部質心 XYZ 分別約為 (15.462, 5.959, 1.876) mm 和 (12.945, 5.117, 1.876) mm。位置差由同一步兩版綠塊根節點 XYZ 的歐氏距離換算成 mm。質心不同，因此這一對只比較兩個完整資產的表現。

## 四視角重製

沿用單顆綠塊試跑保存的 `capture/commands.json`，將兩版各自重跑到新目錄，加上 `--headless --image-every 1` 並保留 `--enable_cameras`。左欄是原版、右欄是 BridgeCompound，上排前視、下排腕部。影片以錄製步號同步，事件附近以 1/4 倍速呈現。畫面秒數是模擬時間，公式為步號 ÷ 60。

重製影片的 [合成程式](../../scripts/diagnostics/render_t019_comparison.py) 使用 Pillow 和 FFmpeg。在本機 Linux／WSL 進入已安裝 Pillow 的 Python 環境執行，下例使用系統既有的繁體中文字型。

```bash
run=outputs/entry-level/t019-green-video
python scripts/diagnostics/toy_blocks_manipulation_contact.py compare   "$run/original" "$run/compound" > "$run/compare.json"
python scripts/diagnostics/render_t019_comparison.py   "$run/original" "$run/compound" "$run/compare.json" "$run/t019-green-replay.mp4"   --font /usr/share/fonts/truetype/wqy/wqy-zenhei.ttc
```


### 重製核對

Windows 11、Isaac Sim 5.1.0／DirectX 12，在 `5b4eee9` 與本診斷程式上以原命令檔重跑。逐步回比第一次試跑，兩版各 297 筆非影像欄位完全一致。每路保存 297 張步號對照圖，其中 149 張為新影格。相機沿用[原版配置](../../packages/simulator/src/simulator/tasks/template/single_arm_franka_cfg.py)以 30 Hz 更新，影片保留中間步沿用的影格。**影片圖說：** 第 206 步入盒與第 208 步位置差是 `steps.jsonl` 的物理事件；兩版的前視、腕部畫面在這兩步分別沿用第 205、207 步的影格（`camera_frame` 分別為 103、104），不能將事件步號視為相機新影格時間。影片第 59 步的「首次雙指接觸」指首次記錄接觸對，兩指當步法向力皆為 0 N；第 60–199 步才同時有非零法向力，第 200–202 步仍有接觸對但兩指法向力皆為 0 N。上述區間已從首批與逐步重製版的兩版原始紀錄分別回算一致。兩版各 594 張 PNG，共 1,188 張。離線驗證 60 項測試及 5 項子測試通過。

[下載四視角重製影片（MP4，8.4 秒）](https://github.com/WildPig2077/physical-ai26-course-project/releases/download/t019-green-replay-v1/t019-green-replay.mp4)

影片為 H.264，1,344 × 1,176、60 fps、無音軌。SHA-256 為 `429b508e9f2a0e89328b33cdec09341f1746b9089aa58144b820bb68e32b3edc`。

## 審查修正核對（2026-12-27）

本次只回查既有 `t019-green-01` 與 `t019-green-video` 的 `log.md`、`steps.jsonl` 和影格更新序號，沒有重跑 Isaac Sim。兩批各兩版的雙指接觸對皆為第 59–202 步，雙指非零法向力皆為第 60–199 步；首批 18 組保存步號及逐步重製版第 206、208 步沿用的影格均已核對。本機文件驗證 `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 ../../.venv/bin/python -m pytest tests/test_figures.py tests/test_render.py -q`：11 項通過；七份文件相對連結及 `git diff --check` 通過。執行圖 46 個、個人清單 23 個勾選框的屬性與預設勾選均未變。T019 保留未勾選：三顆正常入盒、放手後的實際接觸與支撐，以及 [PR #44](https://github.com/WildPig2077/physical-ai26-course-project/pull/44) 合併後的整合重跑仍待驗收。
