# Physical AI 專案交接

[回專案首頁](README.md) · [文件總覽](docs/README.md) · [交接歷程](https://github.com/WildPig2077/physical-ai26-course-project/commits/main/HANDOFF.md) · [待合併的工作](https://github.com/WildPig2077/physical-ai26-course-project/pulls)

**2026-12-29，臺灣時間。** 目前主線是 Advanced 紅頂小房子。先完成扶正、夾取、對齊、放穩與撤手，再比較時間和流暢度。**可重現的基準是 [#74 合併版](https://github.com/WildPig2077/physical-ai26-course-project/commit/550aaf4c9a745050f4368373f79a3f7e6aeb4061)**。後續定向試驗和整批複測見 [#75](https://github.com/WildPig2077/physical-ai26-course-project/pull/75)，分開報告。

## 接續工作

| 誰要接手 | 目前知道什麼 | 下一步與驗收方式 |
|---|---|---|
| 扶正與抓放 | 9321 原八題全數承重。第 69 題仍超過原線速門檻，第 75 題則在推動後倒回。 | [第 270 步](docs/advanced-level/house-turn-observer.md#偵測與行動時機)估計翻轉 28.75°，事後量到指尖仍有 0.032 N 接觸力。測試僅用視覺和關節資訊補推，再查完整 24 題與原八題。 |
| 抓取路線 | 已翻正卻被拒的兩題，9323 第 62 題放行原候選搜尋後成屋。9322 第 70 題原 64 組皆未通過。 | 第 70 題降爪仍抓空，同一抓姿提早 4 步閉合後完成。兩題及各自相反倒向都完成。第 62 題有一步在持續閉爪前碰頂，第 70 題重現相同軌跡。兩個改動仍屬定向診斷，沒有改預設。 |
| 評估與報告 | 原版、首版、修正版在同樣三批的承重完成分別為 61、69、67 題，分母各 72。首版保留為候選。 | 9321 完整重跑支持先保留首版。先看補推能否改善修正版第 75 題，再決定用途。原線速照常揭露。不得把重跑或定向補測加進 96 題。 |

## 可引用的結果

以下為本組的固定實測值。不同列的任務與分母各自獨立，均未代表課程私有評測成績。

| 任務與版本 | 結果 | 回查 |
|---|---|---|
| Entry · BlockIL v1 | 公開場景 50/50 入盒。移盒診斷 54/54 入盒、52/54 通過額外穩定檢查。開爪位置幾乎不隨盒移動。 | [報告](docs/entry-level/report.pdf) · [公開逐題表](docs/entry-level/blockil/public50.csv) · [移盒逐題表](docs/entry-level/blockil/box54.csv) |
| Advanced · 直立起步 | 固定方向 v4 在本機、GlowsAI 各 20/20。兩件都旋轉時，前視原版 47/48，另測覆蓋缺口 20/21。 | [固定方向](docs/advanced-level/house-assembly-baseline.md) · [方向泛化](docs/advanced-level/house-xy-yaw-d-seeds.md) · [補測](docs/advanced-level/house-xy-yaw-gaps.md) |
| Advanced · 紅頂側倒，綠橋直立 | 48 個位置與偏航組合各測兩個倒向。原版到修正版，承重由 **79/96 增至 89/96**，原判定由 **75/96 增至 85/96**。5 題未翻正，2 題抓姿被拒。 | [完整判定、逐題證據與重現指令](docs/advanced-level/house-side-recovery.md) |

**讀分數時先看分母。** 9321 原八題是先前未通過原判定的子集。原本兩題已承重，修正版補回六題，承重 2/8 → 8/8，原判定 0/8 → 7/8。四批 96 題為開發擺位，包含已看過的 9323。課程 §2.2、§6.4 要求自訂任務與改進評估，以下兩個判據由本組設計。

- [承重完成](scripts/diagnostics/house_righting/completion.py)要求最後 30 步持續對齊、開爪撤手，紅頂由綠橋支撐，綠橋由桌面支撐，紅頂不靠桌面，手臂不再接觸兩物。
- [原判定](packages/simulator/src/simulator/tasks/house_assembly/success.py)保留兩物連續 30 步的線速各低於 15 mm/s 等條件。四題已承重但紅頂超速。這批末速未用於 v4 擬合，未測過用這些回合重新訓練的效果。

## 從哪裡開始重現

1. 先看[環境與重現清單](docs/advanced-level/reproducibility-checklist.md)及[重設和配對規則](docs/advanced-level/house-assembly-protocol.md)。保留程式版本、任務、起步設定、種子和輸出目錄。比對使用批次種子、題號及家族編號，單看題號無法定位擺位。
2. [VisualIL v4](docs/advanced-level/house-visual-il.md)用 55 筆示範，權重 SHA-256 開頭為 `db42e1aff668`。程式預設訓練 v1，重訓 v4 須指定 `--version 4`。側倒任務另用視覺與幾何控制器，不能把完整任務的表現當成單一模型的成功率。
3. [主實驗](docs/advanced-level/house-side-recovery.md)使用 Isaac Sim 5.1.0、60 Hz 物理、30 Hz 雙相機。原版用 `--gate-trim`，首版再加 `--recovery`，修正版再加 `--refined-handoff`。重跑後以[逐回合稽核](scripts/diagnostics/house_righting/audit.py)與[配對程式](scripts/diagnostics/house_righting/recovery_compare.py)核對。
4. Git 內有程式、摘要和去識別逐題表。完整重播需組內保管的權重、原始軌跡和影像。請勿將個人資訊、登入資料、原始資料包或權重寫入 GitHub。

## 實驗紀錄

| 日期（臺灣） | 完成的工作 | 證據和版本 |
|---|---|---|
| 12/29 | 9323 第 60～63 題承重 3/4 → 4/4，原判定 2/4 → 3/4。第 62 題在另一次起步也完成，第 61 題仍超速。 | [雙向複測](docs/advanced-level/house-bridge-search.md#換成同批四題會怎樣) · [八份執行紀錄](docs/advanced-level/evidence/bridge-paired-9323.csv) |
| 12/29 | 401 筆歷史回查只有兩筆符合短推條件，對應同一個擺位和同一份物理軌跡。另有 41 筆不適用、11 筆無法判斷。 | [觸發條件與重現](docs/advanced-level/house-tip-assist.md) · [逐筆回查](docs/advanced-level/evidence/tip-assist-screen.csv) |
| 12/29 | 9322 第 68～71 題由 3/4 增至 4/4。第 70 題與單跑軌跡相同，只計為同一個擺位。 | [兩個倒向](docs/advanced-level/house-bridge-search.md#換成同批四題會怎樣) · [八份執行紀錄](docs/advanced-level/evidence/bridge-paired-9322.csv) |
| 12/29 | #75 程式在三個環境交叉通過 947 個不同測試。三個獨立控制器試驗另驗 54、97、109 項，各組有重複。 | [重現方式](docs/advanced-level/house-bridge-search.md#重現這項獨立實驗) · [驗證與版本](https://github.com/WildPig2077/physical-ai26-course-project/pull/75) |
| 12/29 | 9321 全批三版複測。兩次都承重為原版 18/24、首版 24/24、修正版 23/24。 | [逐題核對](docs/advanced-level/evidence/side-repeatability-9321.csv) · [統計方式](docs/advanced-level/house-side-recovery.md#9321-全批重跑) |
| 12/29 | 9322 第 70 題提前 4 步閉爪後成屋，原判定通過。第 652 步之前的命令和記錄的狀態一致。 | [對照結果](docs/advanced-level/house-bridge-search.md#同一個降爪抓姿閉爪提早四步) · [逐項讀值](docs/advanced-level/evidence/ridge-preclose-9322-70.csv) |
| 12/29 | 9322 第 70 題降低夾爪實測失敗。最高只抬升 1.27 mm，兩指互碰 402 步，不能選入成功示範。 | [失敗過程](docs/advanced-level/house-bridge-search.md#沿脊外移再把夾爪放低) · [接觸讀值](docs/advanced-level/evidence/ridge-lower-9322-70.csv) |
| 12/29 | 9321 完整重跑，原版與修正版承重 18/24、23/24，原判定 16/24、22/24。 | [24 題和事件](https://github.com/WildPig2077/physical-ai26-course-project/commit/4b3fcede9a4eec1c82bd3c22513046e01dee391e) |
| 12/29 | 同一擺位兩個倒向都承重的組數由 31/48 增至 41/48。兩題被拒後另查 128 組候選。 | [逐組重算](https://github.com/WildPig2077/physical-ai26-course-project/commit/8b199b6fd0ae912bea1c690be926cb8bea5e0621) · [離線枚舉](https://github.com/WildPig2077/physical-ai26-course-project/commit/e69032be6443c72d943b80fe6724df9eeb268bec) |
| 12/29 | 觀測翻轉角度，另驗證已扶正後的抓取拒絕。 | [前視讀值](https://github.com/WildPig2077/physical-ai26-course-project/commit/de0ac9f60fbd6c3f199bbacb4d076126392a88b3) · [兩對實測](https://github.com/WildPig2077/physical-ai26-course-project/commit/e7e511e3c554591b553018c9e7bda9c0001b22f8) |
| 12/29 | 原八題、四批完整對照、跨顯卡複測與訓練檢查。 | [#74 七段紀錄](https://github.com/WildPig2077/physical-ai26-course-project/pull/74/commits) · [#75 後續紀錄](https://github.com/WildPig2077/physical-ai26-course-project/pull/75/commits) |

Entry 的未合併工作另查 [#45 評估介面](https://github.com/WildPig2077/physical-ai26-course-project/pull/45)、[#53 錄製追蹤](https://github.com/WildPig2077/physical-ai26-course-project/pull/53)、[#57 逐步位姿](https://github.com/WildPig2077/physical-ai26-course-project/pull/57)。任務勾選仍以[驗收細項](docs/entry-level/tasks.md)和[雙人進度圖](docs/entry-level/progress/physical-ai-execution-plan.md)為準。
