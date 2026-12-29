# 積木入盒｜雙人進度圖

[工作索引](../README.md) · [離線互動圖](physical-ai-execution-plan.html) · [KamiTing 清單](physical-ai-tasks-kamiting.md) · [WildPig2077 清單](physical-ai-tasks-wildpig2077.md) · [驗收細項](../tasks.md)

## 分工總覽與平行依賴圖

**A、B、C、D 可以同步準備。** KamiTing 先準備工程診斷和學生介面，WildPig2077 同時做資料追蹤與教師開發。雙方只在共用規格、小批交接、資料定版三個時點一起確認。

```mermaid
flowchart TD
    A["A 工程環境與對齊<br/>KamiTing"]
    B["B 資料蒐集系統<br/>WildPig2077"]
    D["D 學生模型開發<br/>KamiTing"]
    C["C 教師最佳化<br/>WildPig2077"]
    E["E 小批資料交接<br/>雙方"]
    F["F 正式資料蒐集<br/>WildPig2077"]
    G["G 學生訓練與最佳化<br/>KamiTing"]
    H["H 正式評測與交付<br/>雙方"]
    A --> E
    B --> E
    D -. 試訓介面 .-> E
    E --> F
    C --> F
    F --> G
    G --> H
    classDef kami fill:#e6f2ff,stroke:#3877ba,color:#10365f
    classDef wild fill:#ffefde,stroke:#bc6a1e,color:#663609
    classDef both fill:#ddf5ed,stroke:#298467,color:#134d3d
    class A,D,G kami
    class B,C,F wild
    class E,H both
```

實線表示下游需要的交付。虛線表示 D 提供試訓介面。**E 先交樣本，D 才能用它試訓**。C 可先試作，正式比較要等 E 驗證重播與量測。圖中只列主要交付，原 T 編號保留給實作與驗收，不按編號排隊。

## 三次交接

1. **共用規格**　核對批次版本、逐次紀錄、驗收條件與情境切分（T003–T006）。確認後，錄製追蹤與指標試算可並行。
2. **小批交接 · E**　交一段成功示範和一筆失敗紀錄。確認八維重播、試訓與量測（T029、T041）後才正式比較教師。
3. **資料定版 · F**　教師與取樣版本確定後分批錄製。雙方核對可讀性、覆蓋與切分（T036），再開始 G 的正式訓練。

## 八項工作與交付

| 本組工作 | 主責 | 交付與驗收 | 原檢查編號 |
|---|---|---|---|
| [A 工程環境與對齊](../tasks.md#a-工程環境與對齊) | KamiTing | 先備妥診斷和量測。追蹤可用後，核對判定、控制、雙相機、重設與整臂接觸，重跑受影響案例，統一兩端計時。 | T001–T002、T005、T015–T022、T039–T040 |
| [B 資料蒐集系統](../tasks.md#b-資料蒐集系統) | WildPig2077 | 先確認版本、紀錄與切分。串接錄製和保存，核對嘗試、判成功、實際寫入、採用四種數量，包含多環境中止與末輪。 | T003–T004、T006–T014 |
| [C 教師最佳化](../tasks.md#c-教師最佳化) | WildPig2077 | 可先試抓放、避障與釋放。E 通過後在相同開發情境比較教師基準與單項改進，重驗八維重播。 | T030–T031 |
| [D 學生模型開發](../tasks.md#d-學生模型開發) | KamiTing | 先用合成資料接通雙相機、九維狀態與八維輸出。收到 E 的樣本且重播合格後才驗收短訓練、載入權重與自主執行。 | T027–T028 |
| [E 小批資料交接](../tasks.md#e-小批資料交接) | 雙方 | 工程與追蹤通過後先交樣本。平行回讀、重播與驗證量測，另查 #35 的真值對時與用途。先訂容差再比較，串接 D 的試訓結果，由雙方決定是否採用。 | T023–T026、T029、T041 |
| [F 正式資料蒐集](../tasks.md#f-正式資料蒐集) | WildPig2077 | E 通過且教師定版後，依小批證據決定位置與筆數。T035 前確認 #35 保留欄位，再逐批驗證覆蓋、洩漏與回讀重播，學生端確認可讀再定版。 | T032–T036 |
| [G 學生訓練與最佳化](../tasks.md#g-學生訓練與最佳化) | KamiTing | 資料定版後鎖定預算、種子與選模規則。依開發集選一項改動，保留設定、曲線、成本及模型權重位置。 | T037–T038 |
| [H 正式評測與交付](../tasks.md#h-正式評測與交付) | 雙方 | 模型定版後分開跑官方評測和保留情境，比較師生差距。重跑最小流程，核對版本、失敗及限制後交付。 | T042–T046 |

**協作分界**　A 的整臂測試 T019 由 WildPig2077 支援。錄製鏈由 WildPig2077 整合，Rollout 由 KamiTing 整合。T021、T040 若碰到同一支錄製程式，先約好修改時段。共用 GPU 分時實測。

**T019 進度**　已跑單顆綠塊同初態、同命令對照並重錄雙視角。凹槽支撐、同一回合三顆正常入盒後的接觸與支撐，以及 PR #44 合併後的整合驗收待做。[試跑報告](../toy-blocks-manipulation-contact.md) · [PR #46 已合併，T019 部分交付](https://github.com/WildPig2077/physical-ai26-course-project/pull/46)

**驗收進度**　[PR #55](https://github.com/WildPig2077/physical-ai26-course-project/pull/55) 的 T007–T014 與 [PR #50](https://github.com/WildPig2077/physical-ai26-course-project/pull/50) 的 T015、T016、T039 加上 T001–T006，合計 **17/46** 項。WildPig2077 11/23、KamiTing 6/23。詳見[驗收細項](../tasks.md)及 [2026-12-28 GitHub 快照](github-status-2026-12-28.md)。

**B 追蹤驗收**　T007–T014 依 [PR #44](https://github.com/WildPig2077/physical-ai26-course-project/pull/44) 及[逐次追蹤驗收](../attempt-tracking-validation.md)勾選，限已測的新建 LeRobot v3、雙環境及雙相機路徑。續錄、搬運中掉落對照與正式品質重播待驗。

**目前證據**　[PR #34](https://github.com/WildPig2077/physical-ai26-course-project/pull/34) 核對的 T001–T005 已完成。T006 的 [PR #33](https://github.com/WildPig2077/physical-ai26-course-project/pull/33) 已合併，原[切分契約](../split-contract.md)已通過文件驗收。[盒位取樣](../position-sampling-proposal.md#收納盒的初始位置與途中位移)及途中恢復須另驗。正式取樣範圍及筆數留待 T032 決定。各項工作大小不同，勾選數只用來查漏。正式完成以已合併 PR 及驗收證據為準。

**A 工程驗收**　[入盒判定與保存 T015](../toy-blocks-success.md)（[PR #48](https://github.com/WildPig2077/physical-ai26-course-project/pull/48)）及[共用評估程式 T039](../toy-blocks-metrics.md)（[PR #43](https://github.com/WildPig2077/physical-ai26-course-project/pull/43)）已通過。[T016 控制對齊](../engineering-diagnostics.md#t016-cross-reset)（[PR #16](https://github.com/WildPig2077/physical-ai26-course-project/pull/16)、[PR #48](https://github.com/WildPig2077/physical-ai26-course-project/pull/48)）已通過。T018 仍須驗證實牆下的起步及移動，正式蒐集待整合回歸。

## 範圍與依據

**課程**　依作業 §5.4–5.8、§6.4 蒐集與驗證示範、訓練並報告泛化。保留[官方公開評測](../../../eval/toy_blocks_collection_eval.py)的 60 秒與三顆根節點同時入盒判定。

**本組**　依 [#5](https://github.com/WildPig2077/physical-ai26-course-project/issues/5)：純 IL、三顆積木初始 XY 泛化，分列成功率、完成時間、流暢度。WildPig2077 負責 [#4 教師與示範](https://github.com/WildPig2077/physical-ai26-course-project/issues/4)，KamiTing 負責 [#23 工程對齊、學生訓練與評測](https://github.com/WildPig2077/physical-ai26-course-project/issues/23)。切分、量測與交接條件共同確認。

**學生實驗**　D 驗證讀取與自主操作流程。G 依 #23 選定純 IL 基準及至少一項受控改進。S0（ACT）與 S1（CNN＋GRU）比較整體架構。S2 定位、S3 抓取意圖及 S4 平滑損失依開發結果與資源選做。只使用經 [#35](../ground-truth-collection.md) 驗收的訓練標籤作輔助監督，維持官方觀測及八維動作。

<details>
<summary>驗收索引 · M0–M5、量測定義與整合依據</summary>

| 階段 | 工作與依賴 | 完成證據／停止條件 |
| --- | --- | --- |
| M0：規格與版本清單 | 依 #5、[PR #24](https://github.com/WildPig2077/physical-ai26-course-project/pull/24) 整理物理、控制、教師、資料、切分及量測版本。先隔離保留情境。 | 明確區分教師改進、固定資料下學生改進、同情境教師／學生差距；正式採用的參數與理由回填 #5。 |
| M1：工程小批診斷 | 驗證 #2 成功判定、#6 阻尼、#17 雙相機時序、#19 reset 與牆面接觸、#3 碰撞幾何。從此階段開始保留 #18 的全嘗試紀錄。 | 固定初值與命令，能定位第一個分歧；物理、觀測、控制尚未通過的批次只供診斷。 |
| M2：最小交接 | #4 提供一段成功示範、一筆失敗紀錄、初始條件及版本；#23 讀回 LeRobot v3，僅用八維動作重播，再跑短訓練與 checkpoint rollout。 | 來源可追查、首筆時間可對齊、官方八維介面可重現；缺少額外速度目標便無法重現者不進正式資料。 |
| M3：教師與正式資料 | #4 在相同開發情境比較教師改進，驗收實際抓取、滑落、搬運、釋放及穩定入盒，再定資料量與位置網格。 | 分列嘗試、成功、寫入、採用數；提供每顆與聯合排列覆蓋、缺額、回讀重播證據及資料切分。正式資料／訓練前完成物理驗收。 |
| M4：學生基準與改進 | #23 固定已驗收資料、切分、模型基準、預算、種子和選模規則；依開發集先選一項 IL 改動。 | 基準與改進版均有可重跑設定、曲線與自主 rollout；短訓練跑通不等於學生任務已學會。 |
| M5：定版評測 | 模型定版後跑原始公開評測及獨立保留情境；核對教師／學生實際初值、光照、指令。 | 按覆蓋內外與保留類別報成敗；列教師／學生四種成敗組合、配對時間與流暢度、缺測和限制。 |

M1 期間可先準備 M2 的交接格式，T022 與 T040 完成後才交付 T023；正式資料蒐集和訓練須遵守 #3／#5 的物理驗收前提。擴區與等量補採為選做，不綁住主線交付。

## 共用量測與待定決策

- 有效成功率為 S/(S+F)，逾時屬 F；中止、未執行、缺失另列。官方 S/預定回合數保留，分母為零填 N/A。
- 完成時間從 reset 完成至首次三顆同時符合官方幾何判定，以模擬時間計，包含錄製前等待。成功回合報中位數；直接比較另列雙方皆成功的配對數與差值。
- RMS Jerk 為候選，需先固定實測關節速度取樣率、濾波、差分與區間；先驗靜止、等速、急停及不足樣本，不將缺測當零。
- 正式教師、IL 模型、位置區／網格／最低筆數、資料量、預算、評測回合、重播容差與指標取捨皆依 #5 尚未定案。先用小批證據確認，避免憑空指定門檻。

工程盤點與已採用 PR 見[整合矩陣](../integration-matrix.md)。診斷、停止條件與資料隔離見[共用驗收矩陣](../validation-matrix.md)。US1–US5 對照與成功率試算見[驗收說明](physical-ai-execution-explained.html)。

</details>
