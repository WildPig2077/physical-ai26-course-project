# WildPig2077｜積木入盒檢查清單

[工作索引](../README.md) · [雙人進度圖](physical-ai-execution-plan.md) · [完整驗收條件](../tasks.md) · [離線清單](physical-ai-tasks-wildpig2077.html)

先確認 B 的情境切分，同時準備 C 的抓放策略。錄製追蹤通過後補 A 的整臂測試。先小批交接，再正式蒐集。

**已核對**　T003、T004、T006–T014（11/23 項）。T007–T014 依 PR #44 驗收，限已測的新建 LeRobot v3、雙環境與雙相機路徑；續錄、搬運中掉落對照及正式品質重播仍待驗。依合併與驗收證據勾選。展開各工作可查個人細項，所有 T 編號維持原主責。

## B 資料蒐集系統 · 主責

我交付批次版本、情境切分及可追溯的示範索引，分開記錄失敗、中止、漏存與未採用原因。

<details>
<summary>T003–T004、T006–T014 · 個人檢查</summary>

- [x] **T003** 建立批次紀錄範本。每批可追溯程式、教師、物理、控制、資料版本、時間步長與輸出位置。 [PR #31 已合併](https://github.com/WildPig2077/physical-ai26-course-project/pull/31)
- [x] **T004** 定義逐次紀錄。區分成功、失敗、中止、寫入與採用，建立唯一嘗試鍵及配對鍵。 [PR #32 已合併](https://github.com/WildPig2077/physical-ai26-course-project/pull/32)
- [x] **T006** 隔離測試情境。原三顆切分已合併。盒位配對整組隔離，範圍和數量留待 T032。 [PR #33 已合併](https://github.com/WildPig2077/physical-ai26-course-project/pull/33)
- [x] **T007** 建立嘗試紀錄。每次嘗試只有一個識別碼，例外與重複結束可追查。 [PR #44 已合併](https://github.com/WildPig2077/physical-ai26-course-project/pull/44)
- [x] **T008** 串接重設與停止。分開自身失敗、其他環境牽連中斷及手動停止。 [PR #44 已合併](https://github.com/WildPig2077/physical-ai26-course-project/pull/44)
- [x] **T009** 記錄首筆有效影格。保留重設與跳過前五步後的實際位置、時間及有效影格數。 [PR #44 已合併](https://github.com/WildPig2077/physical-ai26-course-project/pull/44)
- [x] **T010** 核對寫入索引。只在保存成功後關聯資料集索引。 [PR #44 已合併](https://github.com/WildPig2077/physical-ai26-course-project/pull/44)
- [x] **T011** 處理末輪和例外。未完成回合不得跨到下一次重設。 [PR #44 已合併](https://github.com/WildPig2077/physical-ai26-course-project/pull/44)
- [x] **T012** 重算資料差額。核對嘗試、成功、寫入、採用四種數量與來源。 [PR #44 已合併](https://github.com/WildPig2077/physical-ai26-course-project/pull/44)
- [x] **T013** 雙環境驗收。一成一敗、交換成功者、牽連中斷、無影格與末輪等案例均可反查。 [PR #44 已合併](https://github.com/WildPig2077/physical-ai26-course-project/pull/44)
- [x] **T014** 交付追蹤操作方式。記錄命令、恢復方法及已驗證的環境數與錄製模式。 [PR #44 已合併](https://github.com/WildPig2077/physical-ai26-course-project/pull/44)

[查看完整條件與檔案路徑](../tasks.md#b-資料蒐集系統)

</details>

## C 教師最佳化 · 主責

我先開發抓放策略。收到交接與量測結論後，再正式比較基準與改進，保留所有嘗試和重播結果。

<details>
<summary>T030–T031 · 個人檢查</summary>

- [ ] **T030** 取得教師基準。用相同開發情境測官方狀態機。不同教師分開記錄，計入失敗。
- [ ] **T031** 改善一項操作。核對夾持對象及盒位改變後的放置，依抓放證據調整並重驗八維重播。

[查看完整條件與檔案路徑](../tasks.md#c-教師最佳化)

</details>

## A 工程環境與對齊 · 支援

我支援 KamiTing 的工程對齊，交付整臂接觸與夾持實測，供 T020 彙整。

<details>
<summary>T019 · 個人檢查</summary>

- [ ] **T019** 驗證實際夾持。對照接觸、滑落、整臂搬運及三顆正常入盒後的接觸與支撐，補足獨立夾具的限制。單顆綠塊試跑已留證據，三顆正常入盒後的接觸與支撐，以及 PR #44 合併後的整合驗收待做。[試跑報告](../toy-blocks-manipulation-contact.md) · [PR #46 已合併，T019 部分交付](https://github.com/WildPig2077/physical-ai26-course-project/pull/46)

[查看完整條件與檔案路徑](../tasks.md#a-工程環境與對齊)

</details>

## E 小批資料交接 · 共同

我交一段成功示範和一筆失敗紀錄，連同初值與版本，並只用回讀的八維命令重播。

<details>
<summary>T023、T025 · 個人檢查</summary>

- [ ] **T023** 提供可追溯樣本。附初值、光照、指令、版本、索引及一成一敗的嘗試鍵。
- [ ] **T025** 重現教師的動作。從對齊的起點執行七軸絕對角度與夾爪。不可額外補送教師速度。若 RMPflow 依賴額外速度，該示範僅供診斷。

[查看完整條件與檔案路徑](../tasks.md#e-小批資料交接)

</details>

## F 正式資料蒐集 · 主責

我依開發案例決定取樣，檢查逐顆及聯合覆蓋。請 KamiTing 讀回後再凍結資料與切分。

<details>
<summary>T032–T036 · 個人檢查</summary>

- [ ] **T032** 確定位置與資料量。依可達性、視野、幾何與採用分布決定積木及盒位網格和筆數。鎖定切分。
- [ ] **T033** 實作隔離取樣。分組抽取積木及盒位，記錄指定值、重抽、實際初值與干涉。
- [ ] **T034** 核對資料覆蓋。核對三顆排列、盒格、兩者組合、相對位置、採用缺額及保留集洩漏。
- [ ] **T035** 分批正式錄製。依 #35 定案欄位分批保存，核對來源、回讀、重播與覆蓋。不同版本分開保存。
- [ ] **T036** 凍結正式資料。確認學生端讀得回，交付資料版本、覆蓋、失敗與教師表現。

[查看完整條件與檔案路徑](../tasks.md#f-正式資料蒐集)

</details>

## H 正式評測與交付 · 共同

我提供配對教師軌跡，重跑最小流程，收齊評測與回歸證據後彙整交付。

<details>
<summary>T044、T046 · 個人檢查</summary>

- [ ] **T044** 驗證可重跑性。依環境、資料、命令與版本重跑小批追蹤和交接流程。
- [ ] **T046** 交付里程碑摘要。彙整教師和學生的操作結果、位置泛化、剩餘限制及未決項。

[查看完整條件與檔案路徑](../tasks.md#h-正式評測與交付)

</details>

## 交接時核對

1. **共用規格**　提供批次與嘗試格式，與 KamiTing 確認情境切分及驗收方法。
2. **小批交接 · E**　T022、T040 通過後交 T023 樣本及 T025 重播證據，收 T029、T041 結論。
3. **資料定版 · F**　T035 前共同確認 #35 欄位，交付資料版本、切分與覆蓋證據，待 KamiTing 讀回後凍結。

錄製鏈由 WildPig2077 整合，Rollout 由 KamiTing 整合。若 T021、T040 需要修改同一檔案，先約好時段。沿用[官方策略介面](../../rollout.md)，經 [#35](../ground-truth-collection.md) 驗收的訓練真值只供輔助監督。每次驗收保留命令、版本、證據與未驗證項。
