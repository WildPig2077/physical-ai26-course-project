# BlockIL｜訓練與公開場景重現

[首頁實驗](../../README.md#視覺對照) · [英文報告](../../docs/entry-level/report.pdf) · [54 回合盒位對照](../../README.md#收納盒位置實驗) · [課程 Rollout 合約](../../docs/rollout.md)

本組的 Entry Level 學生從每個目標的前視 RGB 中心預測七軸絕對關節角度與一維夾爪指令。模型在 Isaac Sim 內執行，無須教師、場景真值、示範索引或執行時逆運動學。固定攝影機、顏色、順序及時間安排是已知限制。請勿把模擬結果直接視為實機驗證。

## 能重現哪些部分

| 項目 | 所需檔案與環境 | 產出 |
|---|---|---|
| 查看數字、測試讀值與連結 | 本分支、Python 3.11、NumPy、pytest、OpenCV | 不需要 GPU 或模型 |
| 重訓 | 訓練專用 LeRobot v3 資料夾、[CPU 依賴](requirements.txt) | NumPy 權重和交叉驗證紀錄 |
| 公開場景抓取與視覺對照 | 學生權重、課程模擬環境、NVIDIA RTX | 原版逐回合 JSONL、步數與成功率 |
| 移盒診斷 | [54 回合讀值](../../docs/entry-level/blockil/box54.csv)和[紅色三角柱軌跡](../../docs/entry-level/blockil/red-prism.csv) | 可離線核對既有結果。公開啟動器固定盒位，不會產生這批移盒資料 |

程式與報告對應課程 §5.4–5.8、§6.4。本組的模型檔及自製示範等待[組內 Hugging Face](https://huggingface.co/physical-ai26-course-project) 寫入權限。目前入口是組織首頁。下列重訓及模擬指令假設已取得相應檔案。所有指令都從專案根目錄執行，輸出請選未使用過的路徑。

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
