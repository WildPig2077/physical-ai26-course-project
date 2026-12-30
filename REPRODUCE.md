# 期末專案重現指南

[英文報告](docs/report/report.pdf) · [報告名稱與程式代號](docs/report/README.md) · [下載與版本](docs/project-resources.md) · [Advanced 逐項清單](docs/advanced-level/reproducibility-checklist.md)

課程 §2.1、§2.2、§5.8 和 §6.4 要求能核對資料、訓練與評估結果。下表列本組實際分母。可先在 CPU 核對既有實驗，再按需用 Isaac Sim 產生新回合。新回合需另列批次，不拼接中斷批次或替換原始失敗。

| 報告實驗 | 已有證據與預期結果 | 可獨立執行的工作 |
|---|---|---|
| Entry 公開設定 | [兩個種子各 25 題](docs/entry-level/blockil/public50.csv)，50/50 首次入盒，中位 25.37 秒 | 檢查原始起步與位置覆蓋、重訓、模擬 |
| Entry 補資料後的新擺位 | [種子 546281](docs/entry-level/paired-audit/README.md)，10 與 24 筆模型各 8/8，粗格覆蓋從 5/8 增為 8/8 | 獨立配對稽核與重測。每個起點只測一次 |
| Entry 視覺與移盒 | [拿掉位置特徵](docs/entry-level/blockil/paired12.csv)由 12/12 降到 3/12。[六個擺位各九盒位](docs/entry-level/blockil/box54.csv)，54/54 入盒、52/54 末段穩定 | 配對重測與末窗評分。兩批不併入 50 題 |
| Advanced 直立堆疊 | [固定 30 題](docs/advanced-level/house-heldout-v4.md)原判定與支撐稽核皆 30/30，中位 12.30 秒 | 核對表格、重訓、模擬、原判定與支撐分開稽核 |
| Advanced 位置與雙物件偏航 | [48 個開發擺位](docs/advanced-level/house-xy-yaw-d-seeds.md)完成 47 題，另[補測 21 題](docs/advanced-level/house-xy-yaw-gaps.md)完成 20 題 | 查核各自的種子、位置、轉角格、逐題結果與重跑方式 |
| Advanced 側倒 | [開發 96 題](docs/advanced-level/house-grasp-review.md)主模型基準推動 86/96、自適應指墊平移 90/96。[新擺位](docs/advanced-level/house-side-transfer.md)兩版均 40/48 | 核對每版逐題表。重跑須先取得對應歷史原始碼與補丁 |

## 1. 準備環境與資料

以下指令從倉庫根目錄執行，使用 Bash 和新的輸出路徑。先按[課程安裝文件](docs/getting_started.md)建立一般驗證環境與模擬環境。模擬採 Python 3.11、Isaac Sim 5.1.0、Isaac Lab 與 LeIsaac。各節使用不同環境，切換 shell 後請重新設定路徑變數。不要在模擬環境升級訓練依賴。

先依[下載與核對](docs/project-resources.md#下載與核對)用獲授權帳號下載並比對 SHA-256。組內 GitHub、HF 資料與 HF 模型各需讀權。資料集總表連到各個版本，預設分支保存原始手動示範，教師示範請用下載範例的指定版本。不要將 token 放入命令或 Git。

```bash
D="$PWD/outputs/reproduction/dataset/project-data"
M="$PWD/outputs/reproduction/model/checkpoints"
R="$PWD/outputs/recheck"
mkdir -p "$R"
```

## 2. CPU 重算

**一般驗證環境。** 使用本倉庫的 data_verification 套件。以下兩個 JSONL 只將 header 的評測程式和 checkpoint 路徑改為相對路徑，保留 50 回合的 XYZ、燈光、語句與成敗。測試以[報告中每題的 SHA-256](docs/report/assets/entry-rollouts.csv)檢查輸入。無需載入模擬器或影片即可重算覆蓋。

```bash
python scripts/store.py ingest --dataset "$D/entry/teacher-v1" --name entry10 --stores "$R/stores"
for grid in teacher public; do
  python scripts/store.py compare --store "$R/stores/entry10" --spec "scripts/blockil/$grid.ttl" \
    --rollout-log docs/entry-level/blockil/public-271828.jsonl docs/entry-level/blockil/public-314159.jsonl --no-figures
done
python scripts/store.py ingest --dataset "$D/advanced/house_assembly_iter1" --name house55 \
  --task HCIS-HouseAssembly-SingleArm-v0 --stores "$R/stores"
python scripts/store.py verify --store "$R/stores/house55" \
  --spec docs/advanced-level/specs/object_pose.ttl docs/advanced-level/specs/relative_pose.ttl --no-figures
```

Entry 粗格每格至少 2 筆，三顆都落在合格格內才算覆蓋。兩批分別有 14、10 題覆蓋，合計 24/24 成功，另 26/26 也成功。細格每格至少 5 筆，全部 50 題在覆蓋外，覆蓋內成功率無法估計。Advanced 的兩個物件各 4/8 格達標，相對位置 4/8 格達標。未達完整覆蓋為預期結果。[規格與查詢](docs/advanced-level/house-coverage.md)

**擬合環境。** 另建 Python 3.11 虛擬環境，使用單執行緒線性代數。對照時以原權重為準。平台、函式庫與壓縮方式都可能影響重訓 NPZ 雜湊。

```bash
python -m pip install -r scripts/blockil/requirements.txt scipy==1.15.3 pillow pytest
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
python -m pytest -q tests/test_blockil.py tests/test_blockil_reproduction.py
python scripts/blockil/teacher/planner.py "$D/entry/teacher-reference/reference.npz"
python scripts/blockil/fit_dataset.py "$D/entry/teacher-v1" --expect scripts/blockil/inputs.json \
  --reference "$M/entry/blockil-v1/model.npz" --out "$R/fit10/model.npz"
python scripts/blockil/fit_dataset.py "$D/entry/teacher-v2" --out "$R/fit24/model.npz"
python scripts/blockil/report_errors.py "$D/entry" --out "$R/errors.csv"
python scripts/advanced/house_visual_il.py --dataset "$D/advanced/house_assembly_iter1" --version 4 --out "$R/fit55"
python scripts/advanced/house_visual_il.py --dataset "$D/advanced/house_assembly_batch08_20261230" --version 4 --out "$R/fit7"
python scripts/advanced/coverage_refit.py --advanced "$D/advanced" --out "$R/coverage-refit.csv"
```

- Entry 兩次擬合共用 10 筆，24 筆版追加 14 筆。兩筆固定開發示範均不參訓。[重算誤差表](docs/report/assets/blockil-errors.csv)含 38 列。教師重建與篩選見[錄製說明](scripts/blockil/README.md#6-自訂教師與錄製)。
- Advanced 55 筆和 7 筆是兩次獨立擬合。只有 55 筆版參與正式直立保留測試。另見[兩組 44 筆覆蓋對照](docs/advanced-level/house-coverage-refit.md)，離線位置誤差與自主成功率分開解讀。
- 重建英文報告請依[報告說明](docs/report/README.md#重建與檢查)安裝 PDF 工具，使用完整證據及 `--final`。這項測試可離線執行，不需下載模型。

## 3. Isaac Sim 重跑

在模擬環境依課程設定路徑後重設第 1 節的變數。所有評分從首個計分命令起算。若只想在 CPU 檢查 Entry 的程式接點及移盒計畫，將 `--prepare-only` 加到對應指令末尾，另選輸出名稱。

```bash
source scripts/sim_env.sh
E="$M/entry/blockil-v1/model.npz"
for seed in 271828 314159; do
  python scripts/blockil/run_public.py "$E" "$R/public-$seed" --seed "$seed" --envs 25
done
python scripts/blockil/run_public.py "$E" "$R/full" --seed 443 --envs 12
python scripts/blockil/run_public.py "$E" "$R/zero" --seed 443 --envs 12 --zero-xy
python scripts/blockil/run_public.py "$R/fit24/model.npz" "$R/expanded" --seed 443 --envs 12
python scripts/blockil/run_box.py "$E" "$R/box54"
python scripts/advanced/eval_house_visual_il.py --policy vision --model-dir "$M/advanced/visual-il-v4-55" \
  --out-dir "$R/upright" --cases docs/advanced-level/splits/heldout_cases.json \
  --action-horizon 1 --headless --device cuda:0 --enable_cameras
```

Entry 公開設定以三個根節點第一次同時入盒計分，使用本組載入器。固定種子、平行數與排序，配對前逐題核對 `factors` 和 `instruction`。移盒單獨跑滿 1,615 步，詳見[移盒實驗](scripts/blockil/README.md#7-移盒實驗)。

Advanced 使用切分檔內種子 20261229，J2 起始 −34°，五步暖機、FXAA、60 Hz 物理與控制、30 Hz 雙鏡。直立測試預留 35 GB，完整跑完 30 題。接續[逐步判分與影像核對](docs/advanced-level/house-heldout-v4.md#重現)，將該文件的 `$out/run` 換成此次 `$R/upright`。開發集另用 [dev_cases.json](docs/advanced-level/splits/dev_cases.json)。

## 4. 側倒控制器的獨立版本

基準推動與自適應指墊平移使用不同程式版本。以完整 Git 歷史在倉庫根目錄準備兩個新目錄。先套用指墊補丁，再加兩個轉移種子。

```bash
P="$PWD/docs/advanced-level/evidence"
git worktree add --detach ../advanced-transfer-a e3c20af80bba54a9c29dbac65a594bc957a1864b
git worktree add --detach ../advanced-transfer-t 0c22865ef0bd82cc3a46d56cc3841fedda15958d
git -C ../advanced-transfer-t apply "$P/pad-slide58.patch"
git -C ../advanced-transfer-a apply "$P/side-transfer-seeds.patch"
git -C ../advanced-transfer-t apply "$P/side-transfer-seeds.patch"
```

在兩個目錄分別按[轉移實驗的執行與回讀](docs/advanced-level/house-side-transfer.md#重跑)跑 9324、9325，各 12 組擺位乘兩個倒向，每版 48 題。兩版皆使用 `$M/advanced/visual-il-v4-55`。開發四版的 9318、9321、9322、9323 各 24 題另按[來源與控制參數](docs/advanced-level/house-grasp-review.md)及[七筆版複測](docs/advanced-level/house-seven-recheck.md)核對，不把早期控制器或局部探針併入。

**驗證界線。** 本次整理在 CPU 端重算兩批 Entry 覆蓋、29 筆教師命令與篩選、原移盒軌跡的 54 筆結果。在本機 Isaac Sim 重錄教師最小批次 proof01，兩筆都通過篩選，詳見[回讀與限制](scripts/blockil/README.md#6-自訂教師與錄製)。其他教師批次與新移盒入口尚未重跑 GPU。原始大體積物理軌跡及所有中間影像未隨 Git 提供，公開場景與移盒的影像或接觸可能因設備而異。無 GPU 時可核對逐題資料及報告，不能藉此宣稱再次取得相同成功率。
