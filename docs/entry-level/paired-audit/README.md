# Entry｜新增 14 筆示範後，同一批新擺位更容易完成嗎？

依課程 §5.7、§5.8、§6.4，以[公開積木任務](../../../eval/toy_blocks_collection_eval.py)比較 [BlockIL 兩個模型](../../../scripts/blockil/README.md)。本組在原有 50 題與開發測試結束後，另外固定種子 `546281`，每個模型各跑一個批次的 8 個平行環境，各擺位只測一次。這是補充診斷，不併入原 50 題，也未用來選模型。

## 結果

| 教師示範 | 粗網格涵蓋的測試擺位 | 官方判定通過 | 模擬完成時間中位數 |
|---|---:|---:|---:|
| 10 筆 | 5/8 | 8/8 | 25.37 秒 |
| 24 筆 | 8/8 | 8/8 | 25.37 秒 |

第 2、3、5 題（從 0 起算）從未涵蓋變為涵蓋，這三題使用原模型也都能成功。16 次執行全在第 1,522 步通過。補充示範改善了這組起點的資料涵蓋率。在這 8 題看不到成功率或完成時間改善，也不能由此認定兩模型在其他場景等效。

[8 組配對逐題紀錄](paired.csv)保存兩批共同的三色根節點 XYZ（環境座標，公尺）、光線、指令及兩模型結果。用官方記錄的 `factors`、`instruction` 逐項比對，並與[歷次評估雜湊](../../report/assets/entry-rollouts.csv)比對，排除完全相同的場景與指令。這些欄位不能保證像素、關節與所有隱含物理狀態相同。

- **成功與時間**　官方規則首次偵測三顆物件根節點同時落在盒內即通過，上限 60 秒。成功時間為首次終止步數除以 60，取成功回合的中位數。未要求張爪或靜止。
- **涵蓋狀態**　依[每格至少兩筆的 4 cm 粗網格](../../../scripts/blockil/teacher.ttl)及[各格訓練筆數](../blockil/coverage.csv)，同一回合的三個起點都達標才算涵蓋。這裡統計測試回合，分母為 8，與統計訓練格數的 12 不同。
- **最近示範**　取 24 筆訓練資料（含原 10 筆）各自首列，以三顆對應物件的 XY 歐式距離最大值代表兩佈局的差異，再取離該題最近的一筆。8 題中的最小距離為 13.66 mm。測試採 reset 後座標，第一列示範可能已有物理運動。

## 重跑

參照[權重與資料](../../project-resources.md)與[訓練指令](../../../scripts/blockil/README.md)取得兩份模型及教師 24 筆資料。在已設定課程環境的倉庫根目錄執行，三個輸出路徑都需尚未存在。最後一步只需 Python 與 PyArrow，讀取兩次課程 JSONL、時間紀錄及教師資料。

```sh
python scripts/blockil/run_public.py outputs/fit-v1/model.npz outputs/new-ten --seed 546281 --envs 8
python scripts/blockil/run_public.py outputs/fit-v2/model.npz outputs/new-twentyfour --seed 546281 --envs 8
python docs/entry-level/paired-audit/audit.py outputs/new-ten outputs/new-twentyfour datasets/teacher-v2 outputs/new-paired.csv
```

本次使用 Windows、RTX 5070 Ti Laptop、Direct3D 12、Isaac Sim 5.1.0、Isaac Lab `4df6560e187f` 與本組程式 `8c77a153a351` 為基礎。兩批啟動器之間將模型載入抽成函式（指紋前綴 `f8232496d20e`、`744972feccd2`），實際執行的 `local_rollout.py` 逐位元相同（SHA-256 前綴 `5e5aa9d6b52a`），策略、計步、模型介面及評估器雜湊也相同。啟動器接入自訂 NPZ 推論與被動計步，沒有修改公開成功條件。模型 SHA-256 必須與[核對程式](audit.py)所列指紋吻合。若重訓平台的浮點運算產生不同權重，應另做模型等價性驗證，再把結果獨立標示。

