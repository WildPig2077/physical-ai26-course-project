# GitHub 進度核對｜2026-12-28

> 以下保留 12 月 28 日的審查狀態及當時計數。最新勾選與驗收證據見[雙人進度圖](physical-ai-execution-plan.md)和[驗收細項](../tasks.md)。

本次以 GitHub CLI 核對全部 PR、Issue、最新討論與本機工作樹。同步基準 `origin/main@5bde8d9`；PR 狀態是查詢時快照，後續以連結為準。課程 §5.4–5.8、§6.4 要求示範、泛化、訓練與評測證據；本組依 [T001–T046](../tasks.md)原條件驗收，待審與部分交付不勾選。

## 目前可交接與阻擋

| 本組交付／來源 | 已有證據與驗證範圍 | 下一步 |
|---|---|---|
| B／#44 已合併 | T007–T014：逐次紀錄、寫入索引、對帳、雙環境九種控制測例及操作指南。見[驗收報告](../attempt-tracking-validation.md)。 | 已測新建 LeRobot v3 路徑可用。續錄、搬運中掉落對照及正式品質重播待驗；未放行正式資料。 |
| A／#43、#48 已合併；#50 待審 | 共用評分、控制及判定已有交付；新增 T015、T016、T039 驗收標記由 #50 處理。 | 本次保留這三項原勾選，避免提前採用待審驗收。 |
| A／#46 已合併 | T019 只有單顆綠塊原版／BridgeCompound 同命令前測。 | 三顆自然入盒後的接觸、支撐與整合回歸待補，T019 未勾選。 |
| A／#51、#52 待審 | FXAA、60 Hz、重設重繪與 J2 −34° 為候選決策；定位容差有局部實測。 | 確認 T020 決策，T021 整合後執行 T022 正式抓放、遮擋與重播回歸。教師本機另有 −26° 診斷，兩者不得混作共用定案。 |
| A、E／#45、#49 待審 | T040 計時量測與 T041 選模前測。 | 整合正式入口，再用小批一成一敗確認量測，尚未放行 T030。 |
| D／#47 已合併 | ACT 合成試訓與載入前測。 | 真實成功示範重播及小樣本自主操作待驗，T027–T028 未勾選。 |
| 教師／#4 最新留言 | 組員回報 teleop3 共 11 筆，通過 T012、雙相機與八維回讀；首次達標 28.12–43.23 模擬秒。 | 本輪只核對留言，未下載或獨立回讀資料。優先驗 episode 4、9、10 的放手品質與八維重播；尚未正式採用。 |

人工資料：[1228 手動蒐集](https://huggingface.co/datasets/physical-ai26-course-project/1228-manual-collection)。來源為 [#4](https://github.com/WildPig2077/physical-ai26-course-project/issues/4)最新進度，並非本輪新增實測。

## 本機整理與進度計數

- 主工作目錄乾淨，已從 `5b4eee9` 快轉至 `5bde8d9`，保留其他工作樹。
- `teacher-dev` 的 16 個未提交檔案以快照整理至最新 main 的獨立分支 `feat/teacher-recording-handoff`（[Draft PR #53](https://github.com/WildPig2077/physical-ai26-course-project/pull/53)），包含接觸診斷、人工逐次追蹤、首次達標、逐 episode 封口及教師草案。原修改保留。`teacher-baseline` 的舊草案已被新版內容涵蓋，原檔仍保留。
- 舊 `feat/windows-sim-launcher` 有尚未推送提交；其 PR #22 已關閉未合併。原分支推送保存歷史；另由最新 main 的 `chore/windows-local-cleanup` 提取仍有效的忽略規則及 Makefile PATH 引號修正送審（[PR #54](https://github.com/WildPig2077/physical-ai26-course-project/pull/54)）。原提交的 GlowsAI 指南刪除與過期協作規則不套用。
- 原 T001–T006 共 6 項，加上 #44 符合原條件的 T007–T014 共 8 項，合計 **14/46**。分母是 T001–T046 各一次，非工作量。WildPig2077 **11/23**，KamiTing **3/23**；A 3/13、B 11/11，C–H 仍 0。
- 既有 #50 若通過合併，再獨立核對其 T015、T016、T039；本次不更動該 PR。

## 所有 PR

下表狀態來自 GitHub；已關閉指未合併。舊 PR 不因本輪同步而重開或計入完成。

| PR（GitHub 快照） | 狀態 | 交付標題 |
|---|---|---|
| [#54](https://github.com/WildPig2077/physical-ai26-course-project/pull/54) | 待審 | 本次整理：個人 Windows 環境忽略與 L40S PATH 引號 |
| [#53](https://github.com/WildPig2077/physical-ai26-course-project/pull/53) | 待審（Draft） | 本次整理：教師與人工錄製追蹤、逐筆封口及接觸診斷 |
| [#52](https://github.com/WildPig2077/physical-ai26-course-project/pull/52) | 待審（Draft） | docs: 彙整 T020 工程決策草稿與 T017 定位容差實測 |
| [#51](https://github.com/WildPig2077/physical-ai26-course-project/pull/51) | 待審 | docs: 修訂 T005 跨回合殘影驗收，補充 T017 雙端 FXAA ×1 實測 |
| [#50](https://github.com/WildPig2077/physical-ai26-course-project/pull/50) | 待審 | docs: 驗收 T015、T016、T039，後牆接觸由 T018 續追 |
| [#49](https://github.com/WildPig2077/physical-ai26-course-project/pull/49) | 待審（Draft） | feat: 整理 T041 A–D 前測與積木開發選模標準 |
| [#48](https://github.com/WildPig2077/physical-ai26-course-project/pull/48) | 已合併 | [A] 補齊 T015–T018 工程前測，記錄重設殘影與連桿觸牆 |
| [#47](https://github.com/WildPig2077/physical-ai26-course-project/pull/47) | 已合併 | [D] 建立 T027–T028 雙相機 ACT 合成試訓與 Rollout 前測 |
| [#46](https://github.com/WildPig2077/physical-ai26-course-project/pull/46) | 已合併 | test: 新增 T019 整臂接觸診斷與原版／BridgeCompound 重播對照 |
| [#45](https://github.com/WildPig2077/physical-ai26-course-project/pull/45) | 待審（Draft） | feat: 新增 T040 積木 Rollout 與教師端獨立量測，驗證 60 秒時序 |
| [#44](https://github.com/WildPig2077/physical-ai26-course-project/pull/44) | 已合併 | feat: 追蹤積木入盒錄製嘗試、驗證寫入與對帳（T007–T014） |
| [#43](https://github.com/WildPig2077/physical-ai26-course-project/pull/43) | 已合併 | feat: 新增 T039 積木入盒共用評估程式與合成驗證 |
| [#42](https://github.com/WildPig2077/physical-ai26-course-project/pull/42) | 已合併 | fix: 修正 Windows 上 store query 匯出 CSV 時的多餘空白列 |
| [#41](https://github.com/WildPig2077/physical-ai26-course-project/pull/41) | 已合併 | docs: 擴充收納盒位置泛化、示範資料驗收與途中位移分析 |
| [#40](https://github.com/WildPig2077/physical-ai26-course-project/pull/40) | 已合併 | test: 驗證連續抓放與八維控制介面的可重現性 |
| [#39](https://github.com/WildPig2077/physical-ai26-course-project/pull/39) | 已合併 | docs: 將積木任務整併為八項工作，整理文件索引與雙人進度圖 |
| [#37](https://github.com/WildPig2077/physical-ai26-course-project/pull/37) | 已合併 | docs: 交接 RMPflow 右指碰盒診斷與五組測試起點 |
| [#36](https://github.com/WildPig2077/physical-ai26-course-project/pull/36) | 已合併 | docs: 定義積木 Ground Truth 蒐集、驗收與 IL 輔助監督範圍 |
| [#34](https://github.com/WildPig2077/physical-ai26-course-project/pull/34) | 已合併 | docs: 同步積木執行圖與任務清單的完成勾選 |
| [#33](https://github.com/WildPig2077/physical-ai26-course-project/pull/33) | 已合併 | docs: 提出積木初始位置 ±20 cm 取樣方案 (T006) |
| [#32](https://github.com/WildPig2077/physical-ai26-course-project/pull/32) | 已合併 | docs: 定義 T004 每次嘗試、逐顆結果與失敗回看紀錄 |
| [#31](https://github.com/WildPig2077/physical-ai26-course-project/pull/31) | 已合併 | docs: 完成 T003 本機執行 manifest 範本與證據保存規則 |
| [#30](https://github.com/WildPig2077/physical-ai26-course-project/pull/30) | 已合併 | docs: 定義積木入盒 US1–US5 共用驗收條件（T005） |
| [#29](https://github.com/WildPig2077/physical-ai26-course-project/pull/29) | 已合併 | docs: 修正雙人進度圖，T005 可與 T003 並行 |
| [#28](https://github.com/WildPig2077/physical-ai26-course-project/pull/28) | 已合併 | docs: 更新 AGENTS.md 與 README.md，補上積木專案分工、交接與實驗驗證規則 |
| [#27](https://github.com/WildPig2077/physical-ai26-course-project/pull/27) | 已合併 | docs: 盤點積木任務的本機環境與五個已合併 PR（T001、T002） |
| [#26](https://github.com/WildPig2077/physical-ai26-course-project/pull/26) | 已合併 | docs: 積木入盒雙人進度圖，提前驗證量測再比較教師 |
| [#25](https://github.com/WildPig2077/physical-ai26-course-project/pull/25) | 已合併 | docs: 積木入盒個人任務分工與平行依賴圖 |
| [#24](https://github.com/WildPig2077/physical-ai26-course-project/pull/24) | 已合併 | docs: 明定積木純 IL 分工、示範交接與操作性能量測 |
| [#22](https://github.com/WildPig2077/physical-ai26-course-project/pull/22) | 已關閉未合併 | fix: Windows 模擬環境沿用課程固定套件清單 |
| [#21](https://github.com/WildPig2077/physical-ai26-course-project/pull/21) | 已合併 | chore: 小組原創內容改採 MITNC-1.0，保留課程框架的 MIT 授權 |
| [#20](https://github.com/WildPig2077/physical-ai26-course-project/pull/20) | 已合併 | [Toy Blocks] 驗證 RMPflow 無途經點避牆與三顆積木抓放 |
| [#16](https://github.com/WildPig2077/physical-ai26-course-project/pull/16) | 已合併 | 修正積木示範的關節阻尼，讓相同命令在示範與 Rollout 產生一致的物理反應 |
| [#15](https://github.com/WildPig2077/physical-ai26-course-project/pull/15) | 已合併 | [Toy Blocks] 修正橋形積木凹槽的假接觸，以獨立夾具驗證碰撞與支撐 |
| [#14](https://github.com/WildPig2077/physical-ai26-course-project/pull/14) | 已關閉未合併 | fix: Windows 模擬器支援完整自訂啟動參數 |
| [#13](https://github.com/WildPig2077/physical-ai26-course-project/pull/13) | 已關閉未合併 | [Toy Blocks] 移除 State Machine 的關節阻尼覆寫，沿用官方 Rollout 設定 |
| [#12](https://github.com/WildPig2077/physical-ai26-course-project/pull/12) | 已合併 | [Toy Blocks] 對齊示範蒐集與公開評測的入盒成功判定 |
| [#11](https://github.com/WildPig2077/physical-ai26-course-project/pull/11) | 已關閉未合併 | [Toy Blocks] 修正橋形積木凹槽碰撞，驗證抓取並統一物理控制變因 |
| [#10](https://github.com/WildPig2077/physical-ai26-course-project/pull/10) | 已合併 | docs: 整合 AGENTS.md 協作規則、積木入盒文件索引與驗收流程 |
| [#9](https://github.com/WildPig2077/physical-ai26-course-project/pull/9) | 已合併 | docs: 新增 Franka Panda 機械手臂控制方式說明 |
| [#8](https://github.com/WildPig2077/physical-ai26-course-project/pull/8) | 已合併 | docs: 新增積木入盒工程對齊規格、開發流程與實驗文件 |
| [#7](https://github.com/WildPig2077/physical-ai26-course-project/pull/7) | 已合併 | docs: 補齊積木入盒 Entry level 流程與三軸泛化方法 |
| [#1](https://github.com/WildPig2077/physical-ai26-course-project/pull/1) | 已合併 | 補上 GlowsAI 操作指南與小組 AI 協作規則 |

## 所有 Issue

Issue 未關閉不代表沒有交付；以下保留原狀態，不替組員結案。

| Issue（GitHub 快照） | 狀態 | 主題 |
|---|---|---|
| [#38](https://github.com/WildPig2077/physical-ai26-course-project/issues/38) | 未關閉 | [Toy Blocks] 驗證物理軌跡紀錄與視覺渲染解耦，支援離線批次生成訓練資料 |
| [#35](https://github.com/WildPig2077/physical-ai26-course-project/issues/35) | 未關閉 | [Toy Blocks] 建立支援視覺定位、空間關係與抓取學習的 Ground Truth 資料蒐集規格 |
| [#23](https://github.com/WildPig2077/physical-ai26-course-project/issues/23) | 未關閉 | [Toy Blocks] 純 IL 學生模型架構、空間理解與位置泛化實驗 |
| [#19](https://github.com/WildPig2077/physical-ai26-course-project/issues/19) | 未關閉 | [Toy Blocks] 釐清後牆對重設姿態與移動避障的影響 |
| [#18](https://github.com/WildPig2077/physical-ai26-course-project/issues/18) | 未關閉 | [Toy Blocks] 追蹤每次示範嘗試，區分取樣不足、操作失敗、回合中斷與資料漏存 |
| [#17](https://github.com/WildPig2077/physical-ai26-course-project/issues/17) | 未關閉 | [Toy Blocks] 示範錄製與 Rollout 在執行同一步動作前，看到的畫面和關節狀態是否一致？ |
| [#6](https://github.com/WildPig2077/physical-ai26-course-project/issues/6) | 已關閉 | [Toy Blocks] State Machine 與 Rollout 關節阻尼設定不一致 |
| [#5](https://github.com/WildPig2077/physical-ai26-course-project/issues/5) | 未關閉 | [Toy Blocks] 純 IL 積木入盒的速度、成功率、流暢度與位置泛化 |
| [#4](https://github.com/WildPig2077/physical-ai26-course-project/issues/4) | 未關閉 | [Toy Blocks] Expert 抓放策略最佳化、示範資料蒐集與位置覆蓋驗證 |
| [#3](https://github.com/WildPig2077/physical-ai26-course-project/issues/3) | 未關閉 | [Toy Blocks] 驗證橋形積木的凸包碰撞是否影響抓取 |
| [#2](https://github.com/WildPig2077/physical-ai26-course-project/issues/2) | 已關閉 | [Toy Blocks] 對齊示範蒐集與公開評測的入盒成功判定 |

## 本次驗證與未驗項目

核對 `gh pr list --state all`、`gh pr view 43/44/46/48`、全部 Issue 及最新討論，對照任務原條件。教師端 Linux 離線回歸 **187 項通過**（既有 torchvision 警告 3 則）。Windows 整理通過忽略規則檢查及 Makefile dry-run。進度頁以 Chromium 核對 T 編號、預設勾選、還原、重新載入與個人小計，結果為 14/46、11/23、3/23；重整及還原均使用 HTML 的 `defaultChecked`，不寫入本機儲存。

本輪不啟動雲端 GPU 或 Isaac Sim，不新增物理或學生任務成績。GlowsAI 主機是否正在運行及實際扣點未有即時來源，不能由 GitHub 推定；本頁的雲端進度指 GitHub 遠端紀錄。正式採用仍須 T020–T022、T040、T041 及小批重播驗收。
