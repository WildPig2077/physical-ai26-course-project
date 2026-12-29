# 積木入盒工作索引

[文件總覽](../README.md) · [專案首頁](../../README.md) · [協作規則](../../AGENTS.md) · [開發與送審流程](development-workflow.md)

[第一階段英文報告](report.pdf) · [收納盒 54 回合互動表](../../README.md#收納盒位置實驗) · [BlockIL 重現指南](../../scripts/blockil/README.md)

[2026-12-28 GitHub PR／Issue 與本機工作快照](progress/github-status-2026-12-28.md)

要確認**現在能做什麼**，先看雙人進度圖。要確認**做完怎麼驗收**，查 [T001–T046 驗收細項](tasks.md)與 [US1–US5 共用驗收矩陣](validation-matrix.md)。

| 查閱內容 | GitHub 閱讀版 | 本機互動版 |
|---|---|---|
| 工作順序與三次交接 | [雙人進度圖](progress/physical-ai-execution-plan.md) | [展開 A–H](progress/physical-ai-execution-plan.html) |
| 工程對齊、學生與評測 | [KamiTing 清單](progress/physical-ai-tasks-kamiting.md) | [試勾清單](progress/physical-ai-tasks-kamiting.html) |
| 資料蒐集與教師 | [WildPig2077 清單](progress/physical-ai-tasks-wildpig2077.md) | [試勾清單](progress/physical-ai-tasks-wildpig2077.html) |
| 驗收問題與指標 | [驗收說明](progress/physical-ai-execution-explained.md) | [成功率試算](progress/physical-ai-execution-explained.html#measure) |

HTML 請在本機用瀏覽器開啟。試勾只在當頁有效，重新整理會回到已驗收進度。

## 依工作找文件

點選工作名稱可直接查看該項的驗收條件。表內連結分開列出本組安排與課程依據。

| 本組工作 | 本組規格與操作 | 課程文件或原始程式 |
|---|---|---|
| [A 工程環境與對齊](tasks.md#a-工程環境與對齊) | [工程對齊規格](engineering-alignment.md) · [T015–T018 前測](engineering-diagnostics.md) · [離線評估 T039](toy-blocks-metrics.md) · [診斷紀錄](#查證實測與版本) | [環境需求](../getting_started.md#31-requirements) |
| [B 資料蒐集系統](tasks.md#b-資料蒐集系統) | [批次紀錄範本](experiment-log-template.md) · [每次嘗試的紀錄規則](attempt-record-contract.md) | [示範錄製](../data_collection.md) |
| [C 教師最佳化](tasks.md#c-教師最佳化) | [教師驗收與對照](https://github.com/WildPig2077/physical-ai26-course-project/issues/4) · [控制方式](../robot-arm-control.md) | [官方狀態機](../../packages/simulator/src/simulator/datagen/state_machine/toy_blocks_collection.py) |
| [D 學生模型開發](tasks.md#d-學生模型開發) | [T027–T028 合成前測](il-smoke-run.md) · [學生架構與 S0–S4 實驗](https://github.com/WildPig2077/physical-ai26-course-project/issues/23) | [策略輸入與執行](../rollout.md) |
| [E 小批資料交接](tasks.md#e-小批資料交接) | [資料集最小保存與交接清單](dataset-handoff.md) · [八維動作重播與試訓](validation-matrix.md#4-us3-官方八維介面交接t023-至-t029) · [T041 量測前測與選模提案](metrics-validation.md) | [資料檢視](../lerobot_dataset_visualizer.md) |
| [F 正式資料蒐集](tasks.md#f-正式資料蒐集) | [位置泛化範圍](https://github.com/WildPig2077/physical-ai26-course-project/issues/5) · [取樣、切分與覆蓋](experiment-protocol.md) | [位置驗證](../object_pose.md) · [驗證流程](../data_verification.md) |
| [G 學生訓練與最佳化](tasks.md#g-學生訓練與最佳化) | [固定資料比較](validation-matrix.md#6-us5-固定資料比較與配對評測t037-至-t043) | [LeRobot 訓練](../lerobot_training.md) |
| [H 正式評測與交付](tasks.md#h-正式評測與交付) | [配對評測與報告](experiment-protocol.md) · [量測自測](validation-matrix.md#7-共用四事件指標配對與量測自測t039-至-t041) | [公開入盒判定](../../eval/toy_blocks_collection_eval.py) |

錄製端與學生端依 [Ground Truth 蒐集規格](ground-truth-collection.md)（[議題 #35](https://github.com/WildPig2077/physical-ai26-course-project/issues/35)）確認標籤。已驗收的訓練真值僅供輔助監督，不得當作學生策略輸入或替代八維動作。

## 查證實測與版本

- **執行環境與版本**　[本機盤點 T001](execution-readiness.md) · [整合與回歸 T002](integration-matrix.md)
- **文件驗證**　[批次範本 T003](t003-manifest-validation.md) · [逐次紀錄 T004](t004-contract-validation.md)
- **座標與相機**　[積木座標與雙相機投影實測](ground-truth/README.md)
- **評測紀錄**　[積木 Rollout 與教師端獨立量測 T040](rollout-measurements.md)
- **模擬診斷**　[入盒與保存](toy-blocks-success.md) · [橋形碰撞](bridge-collision.md) · [關節阻尼](damping-replay.md) · [RMPflow 避牆與抓放](rmpflow-wall-test.md) · [右指碰盒與五組起點](rmpflow-box-contact.md) · [連續抓放與八維動作](continuous-motion/README.md)

## 本組教學頁

[完整實作流程](guides/toy-blocks-implementation-guide.html) · [場景、相機與碰撞](guides/toy-blocks-environment.html) · [三種泛化方法](guides/toy-blocks-generalization-methods.html)

教學頁用來了解操作與選項。本組驗證積木及收納盒的初始 XY 泛化，另測途中盒位改變。見[取樣提案](position-sampling-proposal.md)與[收納盒位移實測](rmpflow-box-contact.md#碰盒後的位移與抓放)。正式實驗採用的版本與參數請查對應批次的紀錄。
