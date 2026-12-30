# Advanced Level · 紅頂小房子

[兩階段英文期末報告](../report/report.pdf) · [逐頁重算與核對](../report/README.md) · [取得示範與模型](../project-resources.md)

[專案首頁](../../README.md) · [專案交接](../../HANDOFF.md) · [文件總覽](../README.md) · [Entry Level](../entry-level/README.md) · [課程新增任務指南](../adding_new_task.md)

**機械手臂能把屋頂放穩嗎？** Franka 需要夾起紅色三角柱，對齊綠橋、開爪再撤離。同一批 20 個固定方向開發擺位，首圖模仿學生 v4 在本機與 GlowsAI 各完成 20/20。提高抓取高度後，獨立重播的閉爪前觸桌降至 0/20，放手附近卻有 15/20 案在一個取樣點量不到指力或支撐。這些是開發集觀察。

**固定方向的獨立保留集。** [30 題全部通過](house-heldout-v4.md)，完成時間中位數 12.30 秒。兩軸都達覆蓋要求的 11 題及至少一軸未達的 19 題均完成。先前的中斷批次完成 18 題，其中 1 題逾時，未與本批加總。

**側倒起步。** 在[相同的 96 題開發情境](house-grasp-review.md#整合版實測)，原 55 筆 v4 加上 G4 控制後 96 題都能放妥、90 題也通過原判定。開發題、[七筆模型複測](house-seven-recheck.md)和[新抽取的 48 題](house-side-transfer.md)分開報告。新題的 A 與 G4 均為 40/48，[兩版失敗位置相同](evidence/side-results-55.svg)。

[示範與權重](../project-resources.md) · [12/30 抓點與降爪對照](house-grasp-review.md) · [二次觀測與指尖間隙](house-pixel-margin.md) · [滑移時重新對準與追蹤](house-ridge-tracking.md)

| 想知道什麼 | 直接查看 |
|---|---|
| 固定抓姿降低 4 mm，兩份模型都能改善嗎？ | [七筆模型重建](house-local-rebuild.md) · [固定抓姿試驗](house-grasp-candidate.md) · [獨立配對](house-grasp-review.md) |
| 哪種學生完成任務？碰桌和逾時怎麼判讀？ | [固定方向實測](house-assembly-baseline.md) · [逐案紀錄](evidence/development.csv) · [閉爪前接觸](evidence/approach-contact.csv) · [離爪與支撐](evidence/release-summary.csv) |
| 模型真的會根據橋位移動嗎？ | [綠橋平移 55 mm 的對照](house-visual-bridge.md) |
| 兩件都換位置和方向，手臂如何轉正或扶正？ | [聯合泛化與 RL 決策](house-assembly-xy-yaw.md) · [80 場起步實測](house-xy-yaw-reset.md) · [逐案紀錄](evidence/xy-yaw-resets.csv) |
| 同時旋轉仍能放穩嗎？哪些倒放能維持？ | [144 回合抓放](house-xy-yaw-rollouts.md) · [逐題成敗](evidence/xy-yaw-rollouts.csv) · [倒放 27 場](house-fallen-start.md) |
| 側倒的紅頂能扶正再抓嗎？ | [四張模擬畫面與 240 次執行](house-righting.md) · [成屋判定](evidence/roof-righting.csv) · [滑移檢查](evidence/roof-push-motion.csv) |
| 為什麼推了只滑、放穩卻逾時？需要 RL 嗎？ | [文獻與接觸診斷](house-manipulation-literature.md) · [60 對放手高度比較](house-xy-yaw-release.md) · [24 次被動落下](evidence/house-passive-stack.csv) |
| 紅頂放好後還在動嗎？ | [速度與支撐力對照](house-speed-followup.md) · [16 次偏心與偏航實驗](house-offcenter.md) · [逐步受力中心](evidence/paired-centres.csv) |
| 首圖看得準嗎？手腕轉得過去嗎？ | [前視盲估](house-xy-yaw-vision.md) · [抓放端點](house-xy-yaw-ik.md) · [第七軸轉角與補測](house-yaw-fallback.md) · [48 場對照](evidence/xy-yaw-summary.csv) |

## 任務設計

課程 §2.2 要求在完成 Entry 後，於模擬中實作原創任務、調整學習流程、擴充資料驗證、提供重現方法。以下位置、判分與時限為本組設計。

1. **已實作的固定方向基準**使用雙物件起始 XY。首個學生命令前有 5 個預備步。接著 20 秒內，屋頂須同時滿足橋面局部位置、方向、貼合、撤爪與速度條件，連續 30 個物理步達標。另驗接觸支撐。詳見[協定](house-assembly-protocol.md)與[判分程式](../../packages/simulator/src/simulator/tasks/house_assembly/success.py)。
2. **直立雙旋轉**使用 12 個位置家族和四種方向條件。三組各跑 48 題，真值 44、前視原版 43、可見輪廓版 45 題完成。只比較兩件都轉的 D 組，首輪分別為 11、11、10 題完成。[新增 36 個 D 家族](house-xy-yaw-d-seeds.md)後，三者合計分別為 44/48、47/48、43/48。方法是示範學得的軌跡結合幾何轉角，詳見[配對分析](house-xy-yaw-rollouts.md)。
3. **倒放與扶正**另列。紅頂可躺在三角端面或斜面，綠橋可側躺或翻面。屋脊朝下會自行倒向斜面。用[原位張爪對照](house-fallen-start.md)辨別自行翻轉，手臂完成扶正和全程成屋分別計分。推動時在目標高度上增加 3 mm，同一台 L40S 原批成屋 20/24，換新批 15/24。七題因手掌尚未對準而撤回。見[完整回合](house-righting.md)。後續在另一台 RTX 4090 對照[起推前 J1、J3 的限幅修正](house-gate-tracking.md)，同批擺位的原版與修正版各完成 16/24 和 21/24，另換新批各完成 14/24 和 16/24。
4. **側倒後的全程對照**以第 3 項的關節修正版為起點。[原先失敗的八題](house-side-recovery.md)都能持續承重。四個完整批次合計 96 題，承重完成由 79 題增至 89 題，含線速條件的原判定由 75 題增至 85 題。把八題單獨重跑的結果另列。後續查核見[完整批次重跑](house-side-recovery.md#9321-全批重跑)、[抓姿與閉爪時機](house-bridge-search.md)及[前視補推](house-tip-assist.md)。

## 資料驗證

[位置與轉角聯合分布](house-xy-yaw-coverage.md)顯示，55 筆示範重播都在綠橋右側。前視原版完成左側 20/20 和右側 27/28 題，48 種相對位置與目標轉角組合中原先有 21 格未測。[每格補測一個新家族](house-xy-yaw-gaps.md)後，實測起步共涵蓋 48 格，新增題獨立完成 20/21。可下載[103 列起步資料](evidence/xy-yaw-d-coverage.csv)重新計算。

[實測 55 筆示範](house-coverage.md)全部來自屋頂在橋右方的擺位。新增的[相對位置軸](../../packages/data_verification/src/data_verification/axes/relative_pose/)以紅減綠的根節點位置檢查缺口。綠橋、紅頂與相對位置都只有 4/8 格達標。這項結果要和任務完成率分開判讀。

| 檔案 | 使用方式 |
|---|---|
| [課程格式範本](../../specs/house_assembly/) | 含待填數值。新增任務時複製後再設定 |
| [本組位置規格](specs/object_pose.ttl) · [相對位置規格](specs/relative_pose.ttl) | 第一輪固定方向實際使用的網格及門檻。新中心與角度版另訂 |
| [開發清單](splits/dev_cases.json) · [保留清單](splits/heldout_cases.json) · [雜湊](splits/sha256.json) | 開發 20 題、保留 30 題。以固定順序執行，禁止用保留題調參或補採 |

## 重現清單

[安裝環境](../getting_started.md) → [重播與判分](reproducibility-checklist.md) → [VisualIL 訓練及自主評測](house-visual-il.md) → [位置覆蓋驗證](house-coverage.md) → [方向起步測試](house-xy-yaw-reset.md)。

程式與去識別量測摘要可在本倉庫查閱。完整重訓需要另備同版示範，重新執行實驗需要 Isaac Sim 和相應套件。原始影像、軌跡與權重未收進 Git。[各批雜湊](evidence/audits.csv)供對照原始執行版本。
