# Physical AI 文件總覽

[專案首頁](../README.md) · [專案交接](../HANDOFF.md) · [環境安裝](getting_started.md) · [協作規則](../AGENTS.md)

## 本組專案

[互動版操作與重建](showcase/README.md) · [試看兩段操作](showcase/media/SOURCE.md) · [選擇 48 題扶正影像](showcase/media/strips/SOURCE.md)

| 要找的內容 | Entry Level · 三顆積木入盒 | Advanced Level · 自訂任務 |
|---|---|---|
| 快速了解 | [BlockIL 操作展示](../README.md#entry-level) · [54 回合互動表](../README.md#收納盒位置實驗) | [任務與進度](advanced-level/README.md) · [側倒案例](../README.md#側倒的屋頂) · [逐題相機圖](showcase/media/transfer/SOURCE.md) |
| 如何判定成功 | [官方評測](../eval/toy_blocks_collection_eval.py) · [本組驗收矩陣](entry-level/validation-matrix.md) | [成功條件與邊界測試](advanced-level/README.md#任務設計) |
| 資料如何驗證 | [交接清單](entry-level/dataset-handoff.md) · [位置取樣](entry-level/position-sampling-proposal.md) | [驗證工具擴充與規格檔](advanced-level/README.md#資料驗證) |
| 如何重現 | [訓練與推論](../scripts/blockil/README.md) · [實驗流程](entry-level/experiment-protocol.md) | [環境、切分與評測清單](advanced-level/README.md#重現清單) |

**接手 Entry 工作**　從 [A–H 工作索引](entry-level/README.md#依工作找文件)與[雙人進度圖](entry-level/progress/physical-ai-execution-plan.md)查目前分工。個人清單見 [KamiTing](entry-level/progress/physical-ai-tasks-kamiting.md) 與 [WildPig2077](entry-level/progress/physical-ai-tasks-wildpig2077.md)。

**兩階段共用**　[機械手臂控制方式](robot-arm-control.md) · [GlowsAI 操作建議](GlowsAI操作建議.md) · [模擬任務](../packages/simulator/src/simulator/tasks/) · [驗證工具](../packages/data_verification/) · [評測設定](../eval/) · [測試](../tests/)

[閱卷與實驗重現入口](../REPRODUCE.md) · [兩組 44 筆重訓與驗證](advanced-level/house-coverage-refit.md)

**[Entry 與 Advanced 英文期末報告](report/report.pdf)**　依課程 §6.4 將兩階段合為 15 頁。可查閱[重算方式與原始圖表](report/README.md)和[組內權重、示範](project-resources.md)。早期的 [BlockIL 報告](entry-level/report.pdf)只涵蓋 Entry。

## 課程文件

| 要做的事 | 查閱文件 |
|---|---|
| 設定環境、跑通範例 | [安裝與入門](getting_started.md) |
| 錄製與檢視示範 | [資料蒐集](data_collection.md) · [LeRobot 資料視覺化](lerobot_dataset_visualizer.md) |
| 驗證資料覆蓋 | [驗證流程](data_verification.md) · [物件位置](object_pose.md)（Entry 選定） |
| 查閱其他泛化方向 | [光照變化](image_augmentation.md) · [用顏色指認物件](object_property.md) |
| 訓練與評測策略 | [LeRobot 訓練](lerobot_training.md) · [Rollout 評測](rollout.md) |
| 擴充模擬任務 | [新增任務](adding_new_task.md) |
