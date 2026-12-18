# 積木入盒｜實驗設計與驗證流程

**主要問題**　在相同訓練預算和新增示範數下，針對位置缺口補採，能否比隨機補採更有效地改善三顆積木的入盒成功率？

[工程對齊規格](engineering-alignment.md) · [開發與協作](development-workflow.md) · [實驗紀錄範本](experiment-log-template.md)

## 1　研究範圍

依課程說明 §2.1 與 [#5 決議](https://github.com/WildPig2077/physical-ai26-course-project/issues/5)，Entry Level 至少選一個官方泛化軸驗證資料集，並在報告說明條件選擇的理由。本組優先完成位置。下表是 [錄製設定](../../packages/simulator/src/simulator/tasks/toy_blocks_collection/toy_blocks_collection_env_cfg.py) 與 [公開評測](../../eval/toy_blocks_collection_eval.py) 的程式預設，基準提交為 `08b71f8`。

| 軸與順序 | 錄製預設 | 公開評測預設 | 可回答的問題 |
|---|---|---|---|
| ① [Object Poses](../object_pose.md) | 每顆積木在各自中心的 X、Y 各 ±5 cm | 中心不同，X、Y 各 ±3 cm | 初始 XY 覆蓋，另測未見排列 |
| ② [Image Augmentations](../image_augmentation.md) | 光源強度 4500–5500，色溫 5300–5900 K | 2500–8000，3000–6500 K | 預算允許時，分開測試強度、色溫及兩者組合 |
| ③ [Object Properties](../object_property.md) | 名稱與顏色指稱權重 99%／1% | 50%／50% | 依模型決定，固定物件顏色，只改任務文字的指稱方式 |

ACT 與 Diffusion Policy 預設忽略任務文字。即使使用語言條件模型，三顆積木都進同一個盒子，成功率仍不足以證明模型能依顏色選取指定物件。初始旋轉、尺寸及實際換色留作延伸研究，需另設紀錄和驗證方法。

## 2　先決定位置範圍與評測切分

先完成[工程驗收 A–E](engineering-alignment.md#驗收總表)的小批診斷。若抓取依賴不存在的支撐面，先修正再重測。原版場景可保留作問題對照，這類示範應隔離。正式大量蒐集前，再確認工作區與保留情境。

### 位置規格草案

[問題 #4](https://github.com/WildPig2077/physical-ai26-course-project/issues/4) 的關鍵在中心也改變。下表以環境局部座標、公尺表示。最後四欄是**以公開範圍診斷資料缺口**的一份規格範例。拿它檢查原始示範時，可能整區都缺資料。

| 物件 | 錄製中心 (X, Y) | 公開中心 (X, Y) | areaXMin | areaXMax | areaYMin | areaYMax |
|---|---|---|---:|---:|---:|---:|
| `green_block` | (3.25, 0.95) | (3.45, 0.82) | 3.42 | 3.48 | 0.79 | 0.85 |
| `blue_block` | (3.40, 0.80) | (3.33, 0.82) | 3.30 | 3.36 | 0.79 | 0.85 |
| `red_block` | (3.50, 0.90) | (3.39, 0.72) | 3.36 | 3.42 | 0.69 | 0.75 |

- **先檢查可操作性。** 看桌面邊界、初始重疊、夾指進入空間、運動學可達性及搬運路徑。現有[隨機化程式](../../packages/simulator/src/simulator/utils/domain_randomization.py)發現根節點 XY 距離小於 0.08 m 時最多重抽五次，仍太近就使用最後一組。逐次核對實際位置。狀態機抓取失敗本身無法證明姿態不可行。
- **格子與門檻要能解釋。** 以 6 cm 寬的範圍試分 `3 × 3`，每格寬 2 cm，便於區分中心、邊和角。每格先試訂 5 筆合格示範，避免單一成功就算覆蓋。每顆 9 格，因此同時記錄三顆的理論下限為 45 回合。實際需求會受間距、失敗率與分布不均影響。依夾爪容許偏移、小批結果與預算定案，記錄原因。這些數字是設計範例，課程未指定。
- **把不同目的的規格分開保存。** 正式訓練規格寫入預定蒐集範圍，公開範圍規格用來看差距。若刻意留空某區，另列保留清單及預期空格，完整呈現驗證結果。不要為了通過驗證補進保留資料或事後降低門檻。

### 預先切分情境

以三顆積木依綠、藍、紅排序的初始 XY、格號組合、光源與指令建立情境清單。分成訓練、開發與保留測試三份，存版本和雜湊。開發集用於定位失敗、選模型與決定補採。保留集只用於方案固定後的比較。檢查實際初值是否重複或跨界，事先定義近似重複的距離容差。更換 seed 無法保證切分有效。

| 自主測試 | 如何保留 | 如何解讀 |
|---|---|---|
| 範圍內新位置 | 訓練出現過的格號組合，保留新的連續座標 | 同區域內的插值 |
| 未見區域 | 在既定工作區內保留指定物件的整格，所有訓練組皆排除 | 空間缺口的影響 |
| 未見排列 | 個別格皆有訓練資料，整組格號從未同時出現 | 三物件組合泛化 |
| 範圍外位置 | 至少一顆超出預定訓練外框，另做物理可行性檢查 | 超出訓練範圍的表現 |

優先設計互斥情境。若同時落入多類，另列交集，總計按唯一回合去重。上述切分、指定位置及失敗明細需另行準備，原版腳本不會自動產生。公開評測保持原始設定，另表報告。其位置、光照與指令會一起改變，單看總分無法歸因於位置。

## 3　從小批示範到資料驗證

下列 Bash 範例從專案根目錄執行，使用[對應環境](development-workflow.md)。先選新的 `RUN_ID` 及資料集名稱。不同 shell 之間沿用相同變數，並確認工作目錄一致。範例只示範原版流程，沿用原始抽樣。正式補採須另記修改後的設定和版本。

### 建立紀錄與錄製

先設定 `HF_USER` 為資料集擁有者名稱。下列編號及種子僅供試跑。建立目錄如失敗就停下檢查，避免沿用舊實驗。

```bash
export RUN_ID=blocks-pilot-001
export DATASET="$RUN_ID" RUN_DIR="outputs/experiments/$RUN_ID"
mkdir -p outputs/experiments
mkdir "$RUN_DIR" &&
  cp docs/entry-level/experiment-log-template.md "$RUN_DIR/log.md" &&
  cp specs/toy_blocks_collection/object_pose.ttl "$RUN_DIR/object_pose.ttl"
```

在模擬器環境依[錄製說明](../data_collection.md)執行。另保留每次嘗試的狀態、初值與失敗階段，詳見[紀錄範本](experiment-log-template.md)。

```bash
python scripts/datagen/generate.py \
  --task HCIS-ToyBlocksCollection-SingleArm-v0 \
  --num_demos 5 --num_envs 1 --seed 17 \
  --device cuda --enable_cameras \
  --record --use_lerobot_recorder \
  --lerobot_dataset_repo_id "${HF_USER:?請先設定 HF_USER}/$DATASET"
```

狀態機的 `--num_demos` 計算嘗試數，平行環境向上取整輪。`--resume` 會計入已有的保存筆數。每批分列原有筆數、實際新增嘗試、狀態機成功、寫入筆數及最終納入筆數。五次試跑只能查流程。先核對影像、關節、動作及任務文字，再建立合格資料版本供驗證和訓練。

### 驗證實際用來訓練的資料

在[規格範本](../../specs/toy_blocks_collection/object_pose.ttl)的副本中，每顆積木各填七個數字。只替換屬性值的 `"TODO"`，數字不加引號。檔頭註解也有相同字串，按順序替換時要跳過。除表列四界外，以上例填 `numCellW=3`、`numCellH=3`、`minEpisodesPerCell=5`。保留原有 Turtle 語法，例如 `cp:minEpisodesPerCell 5 .`。`.ttl` 描述驗證條件，改它不會移動場景物件。

在一般環境執行。`DATASET` 應指向本輪實際要驗證的 LeRobot v3 目錄名稱。每次使用新的 `RUN_ID` 隔開不同輸出。

```bash
export STORE="stores/$RUN_ID" SPEC="$RUN_DIR/object_pose.ttl"
uv run python scripts/store.py ingest \
  --dataset "datasets/${HF_USER:?請先設定 HF_USER}/$DATASET" --name "$RUN_ID"
uv run python scripts/store.py verify --store "$STORE" --spec "$SPEC" \
  --format text --json "$RUN_DIR/verify.json"
```

1. [驗證工具](../data_verification.md)按每顆積木首筆有效影格的 XY 歸格。旋轉、Z、接觸及三顆的聯合分布需另外檢查。每格列嘗試、成功、保存及最終採用數，並另存聯合格號頻數。
2. 區分資料格式錯誤、規格未達及警告。範圍外樣本不計入覆蓋。上例只試跑五次，若有成功保存，驗證時仍應得到覆蓋不足的結果。若無成功示範，先排查錄製流程與失敗原因。資料更新後重新 `ingest`，重建前備份未達格明細與 `figures/` 圖表。
3. 同次驗證多軸時把各軸規格一起傳給 `--spec`，後續 `compare` 使用相同檔案。`verify` 會取代先前的規格與圖表。比較同一軸兩版要求時分開留存兩次結果。

## 4　公平比較補採策略

| 組別 | 訓練資料 | 要回答的問題 |
|---|---|---|
| 基準 | 同一批合格示範 D0 | 改善前表現與缺口在哪裡？ |
| 定向補採 | D0 加 K 筆開發集顯示不足的可訓練區示範 | 補缺口後改善多少？ |
| 隨機補採 | D0 加 K 筆由約定的原抽樣分布隨機補採的示範 | 同樣增加資料量時，定向策略有額外效益嗎？ |

K 按合格且新增的示範數計，兩組沿用相同品質篩選及保留區限制。另報嘗試數、總影格與成本。兩者若抽樣外框也不同，需說明改善可能來自擴大工作區。只跑基準及定向組時，結論限於補採前後差異。

固定模型、觀測欄位、初始化方式、訓練種子組、更新步數、批次大小、資料增強、動作視窗及 checkpoint 選擇規則。模型與預算尚待決定。依 [LeRobot 訓練說明](../lerobot_training.md)設定本機 `--dataset.root`、新的 `--output_dir` 與 `--policy.push_to_hub=false`。記錄實際指令、完整設定、權重版本與開發集選擇依據。若只跑一個訓練種子，明列限制。

## 5　評測、診斷與回報

在模擬器環境依 [Rollout 說明](../rollout.md)設定 `CKPT` 為本輪 `pretrained_model` 的工作副本路徑。[載入程式](../../scripts/rollout.py)可能從 `config.json` 移除不相容欄位，保留原件並記錄實際差異。以下以 ACT 和 50 回合示範指令，模型和回合數須依實驗計畫替換。評分使用正整數 `--eval_rounds`，保留原版時限與資產。

```bash
python scripts/rollout.py \
  --task=eval/toy_blocks_collection_eval.py \
  --policy_type=lerobot-act --policy_checkpoint_path="${CKPT:?請指定模型路徑}" \
  --device=cuda --enable_cameras --num_envs=1 --eval_rounds=50 --seed=42
```

從該次主控台取得 `outputs/rollout/<timestamp>.jsonl` 的確切路徑，設為 `LOG`。核對表頭的評測雜湊、模型與 seed，另存實際 USD 版本。在一般環境用**該模型訓練資料**的 store 執行下列比較。

```bash
uv run python scripts/store.py compare --store "$STORE" --spec "$SPEC" \
  --rollout-log "${LOG:?請指定本次 JSONL}" \
  --format text --json "$RUN_DIR/compare.json"
```

- **先核對分母。** 設成功 S、失敗 F、中止 A、預定回合 R。保留程式印出的公開結果 S/R，另列 `compare` 排除中止後的 S/(S+F)。若 S+F 為 0，記 N/A。假設預定 50 次，30 成功、15 失敗、5 中止，兩者為 30/50 和 30/45。若日誌筆數不足 R，另列缺失並查明原因。
- **再看失敗位置。** `compare` 預設會把未覆蓋回合列為警告，退出碼 0 也要讀取明細。分列各情境及覆蓋內外成功數和分母。即使三顆各自落在達標格，仍可能是沒見過的組合。以影片和接觸證據區分場景異常、示範控制器失敗、模型失誤及原因未明，保留原始成績。
- **最後比較策略。** 使用相同評測設定與種子組，核對每回合實際初值、光照和指令才做配對。列定向組相對隨機組的成功率差（百分點）、雙方各自勝出的回合數及未配對數。跨種子分列，樣本少時限制結論。下一輪補採只根據訓練與開發結果。若已依保留集調整方案，另建新的保留集。
