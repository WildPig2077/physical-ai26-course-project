# BlockIL｜訓練與公開場景重現

[首頁實驗](../../README.md#視覺對照) · [英文期末報告](../../docs/report/report.pdf) · [重現總覽](../../REPRODUCE.md) · [54 回合盒位對照](../../README.md#收納盒位置實驗) · [課程 Rollout 合約](../../docs/rollout.md)

本組的 Entry Level 學生從每個目標的前視 RGB 中心預測七軸絕對關節角度與一維夾爪指令。模型在 Isaac Sim 內執行，無須教師、場景真值、示範索引或執行時逆運動學。固定攝影機、顏色、順序及時間安排是已知限制。請勿把模擬結果直接視為實機驗證。

## 能重現哪些部分

| 項目 | 所需檔案與環境 | 產出 |
|---|---|---|
| 查看數字、測試讀值與連結 | 本分支、Python 3.11、NumPy、pytest、OpenCV | 不需要 GPU 或模型 |
| 重訓 | 訓練專用 LeRobot v3 資料夾、[CPU 依賴](requirements.txt) | NumPy 權重和交叉驗證紀錄 |
| 公開場景抓取與視覺對照 | 學生權重、課程模擬環境、NVIDIA RTX | 原版逐回合 JSONL、步數與成功率 |
| 移盒診斷 | [54 回合讀值](../../docs/entry-level/blockil/box54.csv)和[紅色三角柱軌跡](../../docs/entry-level/blockil/red-prism.csv) | 可離線核對結果。另有[移盒啟動器](run_box.py)重跑兩批 27 環境 |

程式與報告對應課程 §5.4–5.8、§6.4。請依[組內資源與校驗方式](../../docs/project-resources.md)取得原版模型及自製示範，使用 teacher-v1 重現公開場景。下列重訓及模擬指令假設已取得相應檔案。所有指令都從專案根目錄執行，輸出請選未使用過的路徑。

### 1. 離線核對

以 Python 3.11 建立獨立的訓練環境，避免改動 Isaac Sim 依賴。以下使用 Linux shell，Windows 可改用虛擬環境的 `Scripts/python.exe`。

```bash
python3.11 -m venv .venv-blockil
source .venv-blockil/bin/activate
python -m pip install -r scripts/blockil/requirements.txt pytest
python -m pytest -q tests/test_blockil.py
```

測試核對試次、覆蓋分母、54 張末幀的索引、公開腳本接點、缺測處理、影像特徵開關及重設行為。測試中的合成影像沒有進入訓練或報告數據。

### 2. 重訓學生

每份資料的根目錄都要有 `meta/info.json`、`meta/episodes/`、`data/` 和 `videos/observation.images.front/`。每回合 1,615 列，60 列／秒，相機約 30 Hz。所有示範必須有相同抓放順序及開合時序。v1 使用 10 筆，v2 共 24 筆，已包含 v1。兩筆開發示範均排除在外。鍵盤資料只用於 ACT 對照。

```bash
python scripts/blockil/fit_dataset.py datasets/teacher-v1 --expect scripts/blockil/inputs.json --out outputs/fit-v1/model.npz
python scripts/blockil/fit_dataset.py datasets/teacher-v2 --out outputs/fit-v2/model.npz
```

- [v1 指紋](inputs.json)涵蓋實際使用的資料檔和十筆依序排列的動作。若已有原權重，第一行可加 `--reference checkpoints/blockil/model.npz` 在重訓完成後比對每個陣列。
- [讀取程式](reader.py)只解碼前視 RGB 和動作，分別於藍、綠、紅目標前採四幀。使用影像中心的中位數。拿不到中心時，推論回退到訓練均值。
- [迴歸求解](train.py)用標準化的 u、v、u²、v²、uv 預測時序命令。線性項懲罰為 0.002。每種顏色以留一擺位法選二次項懲罰，取閉爪前 6 步至閉爪後 9 步的七軸平均絕對誤差，加上最差折的 0.15 倍。v1 依序選出 0.1、8、1,000,000。
- [推論](policy.py)在三次視覺更新間以開迴路執行。回合重設會清除前一回合的命令、計數器與取樣暫存。

| 模型 | 本組重訓所得 NPZ 的 SHA-256 |
|---|---|
| v1 | `312dd386ec6e43e71d45d89ddb18da03bd0bd9f41a20a6b54dadc0c0e1d80a8b` |
| v2 | `fdc70602261a7035ce1da4c8fe5d9381ce3a44316ff6e9528352c2a0521623f8` |

不同的數值函式庫與影片解碼器可能影響浮點結果。請同時查看逐陣列比較。

### 3. 評估凍結的 v1

在已完成[課程安裝](../../docs/getting_started.md)的模擬環境中執行。實測環境為 Isaac Sim 5.1.0、Python 3.11、PyTorch 2.7.0+cu128、NumPy 1.26.0、OpenCV 4.11、RTX 4090。請先離開上一節的訓練環境。

```bash
source scripts/sim_env.sh
python scripts/blockil/run_public.py outputs/fit-v1/model.npz outputs/plan --prepare-only
python scripts/blockil/run_public.py outputs/fit-v1/model.npz outputs/demo --seed 9182 --envs 1
python scripts/blockil/run_public.py outputs/fit-v1/model.npz outputs/a --seed 271828 --envs 25
python scripts/blockil/run_public.py outputs/fit-v1/model.npz outputs/b --seed 314159 --envs 25
```

[啟動器](run_public.py)在新輸出目錄產生 [Rollout](../rollout.py) 副本和 `rollout.diff`。只接入 [BlockIL 載入器](visual_adapter.py)與[被動步數紀錄](observe.py)，保持[公開任務](../../eval/toy_blocks_collection_eval.py)和終止條件原樣。它使用自訂的 NumPy 模型，無法用原生 ACT 載入器開啟。`--prepare-only` 只核對腳本接點並產生副本。

每個環境一回合。保留原本的平行數，改動數量可能改變隨機抽樣。每批在 `outputs/rollout/` 保存課程 JSONL，另有 `launch.json`、`run.log`、`steps.jsonl` 和 `result.json`。步數計到首次終止，成功率分母為所有有效回合，完成時間中位數只取成功回合。缺測、中止或兩套紀錄不符會報錯。固定盒位的[50 回合結果](../../docs/entry-level/blockil/public50.csv)不含展示和開發對照。

### 4. 重做 12 組視覺對照

```bash
python scripts/blockil/run_public.py outputs/fit-v1/model.npz outputs/paired-v1 --seed 443 --envs 12
python scripts/blockil/run_public.py outputs/fit-v1/model.npz outputs/paired-zero --seed 443 --envs 12 --zero-xy
python scripts/blockil/run_public.py outputs/fit-v2/model.npz outputs/paired-v2 --seed 443 --envs 12
```

`--zero-xy` 保留影像處理、權重及時序，只在回歸前將五個位置特徵設成零。先按 episode 比對三份 JSONL 的 `factors` 與 `instruction`，一致時才進行配對。原實驗的[逐回合對照](../../docs/entry-level/blockil/paired12.csv)另列歸零組同時入盒的最多顆數。精簡啟動器只重跑任務狀態和時間，不回傳額外的物件位置給學生。

### 5. 位置覆蓋

[粗網格](teacher.ttl)和[細網格](public.ttl)是本組設定。用課程一般環境的 [store.py](../store.py) 讀取訓練資料。在同一個 store 依序驗證兩種網格時，請先另存前一次圖表。

```bash
python scripts/store.py ingest --dataset datasets/teacher-v1 --name blockil-v1 --stores stores
python scripts/store.py verify --store stores/blockil-v1 --spec scripts/blockil/teacher.ttl
python scripts/store.py verify --store stores/blockil-v1 --spec scripts/blockil/public.ttl
```

v1 在兩種規格都未全數達標，預期會出現未滿足條件的結果。使用 [分格讀值](../../docs/entry-level/blockil/coverage.csv) 查每格起點數。只有三顆積木的起點格都達門檻，該回合才算在覆蓋內。細網格覆蓋內的分母為 0，成功率未定義。

用[原始起步與成敗紀錄一](../../docs/entry-level/blockil/public-271828.jsonl)及[紀錄二](../../docs/entry-level/blockil/public-314159.jsonl)執行 [store.py compare](../../REPRODUCE.md#2-cpu-重算)。只將標頭的機器路徑改為相對路徑。兩批原始未處理紀錄的 SHA-256 前 12 碼分別為 `fe511dac9ada`、`200dc5152fa8`，不適用於去識別副本。

## 6. 自訂教師與錄製

本組校準一條 1,615 步 Franka 參考軌跡。教師根據先前物理篩選在第十步後量到的三個積木 XYZ 修正抓取點，保持手掌朝向、紅積木額外提高 3 mm，再用阻尼逆運動學轉成七軸位置與開合命令。學生讀取前視影像，不存取這些真值。[原篩選起點與命令雜湊](../../docs/entry-level/blockil/teacher-attempts.csv)的 `reset_*`、`step10_*` 為各環境局部根節點公尺座標。這是預先篩過的 29 次錄製，不能由此推論隨機新題的教師通過率。

由[組內資料庫](https://huggingface.co/datasets/physical-ai26-course-project/1228-manual-collection/tree/8ac3a175b52210c0eeb30a0faf1e630b00a16815/project-data/entry/teacher-reference)取得校準檔。以下用[統一指南](../../REPRODUCE.md)的 `D`、`R` 變數。第一行在 NumPy 1.26.0、SciPy 1.15.3 下離線驗證 29/29 組動作逐位元一致。其餘需課程模擬環境及 SciPy，在新目錄重新採集，沒有覆寫原訓練集。

```bash
python scripts/blockil/teacher/planner.py "$D/entry/teacher-reference/reference.npz"
for run in proof01 prod01 glow01 glow02 upper01; do
  python scripts/blockil/teacher/record.py "$run" "$D/entry/teacher-reference/reference.npz" \
    "$R/teacher/$run" --use_lerobot_recorder
done
```

- [錄製程式](teacher/record.py)沿用 LeRobot Recorder。重設時還原初始關節角、速度與物件姿態，額外繪圖 5 次，這 5 次不推進物理。將預設略過 5 步改為 0，保留 1,615 筆 60 Hz 命令。關節觀測在動作前，物件讀值在動作後。官方公開評測不套用錄製的改動。
- [品質篩選](teacher/quality.py)要求每顆有連續 5 步雙指接觸各 >0.1 N 且抬高 >30 mm，末 30 步皆在盒中、相對最後位置最大位移 <2 mm、雙指對物件接觸力 <0.1 N，另查非指部碰撞和碰盒。未歸屬接觸殘差 >0.1 N 在首步記錄但不排除，之後出現則剔除。原始 29 題皆有首步旗標，3 題後續也有而被排除。
- 每批以 `attempts.json` 的新結果核對原切分。第一批 2 筆與第二批前 8 筆合計 10 筆，第二批最後 2 筆固定作開發。後續 9 筆雲端與 5 筆上方紅積木案例補足 24 筆訓練資料。新批若改變成敗或影像，另記差異，不能直接沿用原分割。此程式重建錄製命令和條件，沒有重跑更早的參考軌跡校準、候選池選取與後續跨批合併。重訓用 HF 凍結的合併資料。

**本機重錄檢查。** 在 Isaac Sim 5.1.0、Windows RTX 5070 Ti Laptop 以 `proof01` 重跑兩個環境，含啟動與 AV1 編碼約 153 秒。兩題均在第 1,522 步首次入盒，第 1,615 步後通過品質篩選。兩題第一步都有未歸屬接觸殘差，後續均無。這是重現檢查，不增加訓練或測試回合數。

回讀 LeRobot v3 的 3,230 列，逐值核對八維動作與九維關節觀測，均與 `teacher-v1` 的前兩筆相同。前視及腕部各能解碼 3,230 幀，解析度 640 × 480。以 RGB24 解碼所有影格，與原影片逐幀、逐像素、逐通道取絕對差再平均，前視 0.86147、腕部 0.75695（像素值 0–255）。動作相同仍會有渲染或編碼差異，不要求影片雜湊相同。

## 7. 移盒實驗

[run_box.py](run_box.py)只在新輸出目錄建立評估程式副本。從 271828 前六組擺位重建積木 XYZ 和燈光，每組測試中心及四向 3、6 cm，輪換各環境排列，兩批各 27 題，種子 7261。盒子可以移動。暫停首次入盒即重設的行為，讀取整段 1,615 步。輸出 `plan.json`、兩份物理軌跡及 `results.csv`，不計入公開分數。

- 命令末項由負轉正的第 469、993、1517 步完成後，以兩指連桿原點中點的水平位置減去配對中心盒位的結果並取距離。6 cm 組為 24 回合 × 3 次開爪，共 72 筆的中位數 0.229 mm。
- 各步用當步盒位和姿態把三個根節點轉入盒座標。末 30 步全在盒內、三者相對最後一步的最大三維位移 <2 mm、持續開爪且兩指各 ≥39 mm 才計穩定。原始結果 54/54 曾入盒、52/54 穩定。
- 已在 CPU 核對完整擺位順序及既有兩批原始軌跡。54 個結果與[提交摘要](../../docs/entry-level/blockil/box54.csv)逐筆一致，連續量的最大捨入差 <0.000001 mm。精簡版不另輸出展示用圖片。
