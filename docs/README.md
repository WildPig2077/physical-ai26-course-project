# Physical AI 文件總覽

[專案首頁](../README.md) · [積木入盒工作索引](entry-level/README.md) · [雙人進度圖](entry-level/progress/physical-ai-execution-plan.md) · [協作規則](../AGENTS.md)

## 本組專案

我們用模仿學習完成三顆積木入盒，驗證初始 XY 位置改變時的表現。接手工作可從 [KamiTing 清單](entry-level/progress/physical-ai-tasks-kamiting.md)或 [WildPig2077 清單](entry-level/progress/physical-ai-tasks-wildpig2077.md)開始。要找範本、實測或教學，請依 [A–H 工作項目](entry-level/README.md#依工作找文件)查閱。

本組另整理了[機械手臂控制方式](robot-arm-control.md)與 [GlowsAI 操作建議](GlowsAI操作建議.md)。實驗設定與驗收依[本組規格](entry-level/validation-matrix.md)記錄，公開評測依[課程程式](../eval/toy_blocks_collection_eval.py)判定。

## 課程文件

| 要做的事 | 查閱文件 |
|---|---|
| 設定環境、跑通範例 | [安裝與入門](getting_started.md) |
| 錄製與檢視示範 | [資料蒐集](data_collection.md) · [LeRobot 資料視覺化](lerobot_dataset_visualizer.md) |
| 驗證資料覆蓋 | [驗證流程](data_verification.md) · [物件位置](object_pose.md)（本組選定） |
| 查閱其他泛化方向 | [光照變化](image_augmentation.md) · [用顏色指認物件](object_property.md) |
| 訓練與評測策略 | [LeRobot 訓練](lerobot_training.md) · [Rollout 評測](rollout.md) |
| 擴充模擬任務 | [新增任務](adding_new_task.md) |
