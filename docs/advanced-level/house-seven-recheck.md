# 七筆示範模型的側倒扶正複測

[抓取改進](house-grasp-review.md) · [示範與權重](../project-resources.md) · [固定方向的七筆重建](house-local-rebuild.md) · [另外抽取的新擺位](house-side-transfer.md)

課程 §2.2、§6.4 要求驗證自訂任務的改進。本組要檢查換成另一份視覺模型後，扶正、抓起和堆疊是否仍然可行。這份模型的示範和擬合程式都與原 55 筆版不同。比較控制方法時保持同一份權重，不能用跨模型的差距推算多收一筆示範的效益。

## 怎麼讀表

使用組員提供的七筆示範 v4，權重 SHA-256 開頭為 `8437a65b151e`。每批在同一台 GlowsAI L40S 上分別啟動四個 Isaac Sim 5.1.0 程序，從第 56 到 79 題依序執行。每個種子抽 12 個擺位家族，每個家族有兩個倒向。這些題目已用於開發。

- A 是 [#78](https://github.com/WildPig2077/physical-ai26-course-project/commit/e3c20af80bba54a9c29dbac65a594bc957a1864b)。B 是 [#79](https://github.com/WildPig2077/physical-ai26-course-project/commit/2ef8787c18355e16c3f1954cdd7a1741c84edda0) 允許在指定候選上額外下降 4 mm。
- G2 使用[重試抓點、再次觀測與屋脊追蹤](house-grasp-review.md#整合版實測)，G4 在特定條件下還能[沿屋脊移動指墊](house-grasp-review.md#第-58-題的定向對照)。兩版的額外下降量均設為 0 mm。
- 每格為 **放妥並撤手的題數／通過含線速原判定的題數**，兩項都以該列題數為分母。放妥需末 30 步持續對齊、撤手、屋頂由橋支撐且橋由桌支撐。原判定另要求兩件線速均嚴格低於 15 mm/s。拒絕規劃、無法交接及逾時均保留。

| 本組開發種子 | 題數 | A | B | G2 | G4 | 同題回讀（均與 A 配對） |
|---|---:|---:|---:|---:|---:|---|
| 9318 | 24 | 22／21 | 22／21 | 24／23 | 24／23 | [B](evidence/cloud7-9318.csv) · [G2](evidence/integrated7-h-9318.csv) · [G4](evidence/integrated7-t-9318.csv) |
| 9321 | 24 | 24／21 | 24／21 | 24／21 | 24／21 | [B](evidence/cloud7-9321.csv) · [G2](evidence/integrated7-h-9321.csv) · [G4](evidence/integrated7-t-9321.csv) |
| 9322 | 24 | 23／21 | 23／21 | 23／23 | 24／23 | [B](evidence/cloud7-9322.csv) · [G2](evidence/integrated7-h-9322.csv) · [G4](evidence/integrated7-t-9322.csv) |
| 9323 | 24 | 23／22 | 23／19 | 24／21 | 24／21 | [B](evidence/cloud7-9323.csv) · [G2](evidence/integrated7-h-9323.csv) · [G4](evidence/integrated7-t-9323.csv) |
| **合計** | **96** | **92／85** | **92／82** | **95／88** | **96／88** | [四版摘要](evidence/advanced7-summary.json) |

四批共 384 回合，核對 7,720 張排程影像。每個種子的 A 只跑一次，三份配對表的 A 來自同一批，不能重複計數。

![七筆模型依開發種子、擺位與兩個倒向列出四版本結果](evidence/side-results-7.svg)

綠圓為通過原判定，黃菱形為放妥但超過線速，紅叉為未放妥，黑圈標出非零力碰桌。[384 回合](evidence/advanced7-cases.csv)和 [96 組命令差異](evidence/advanced7-commands.csv)均可逐題核對。

## 同一題能否說明修正有效

**設定和實際下達的動作。** 7 筆模型的 B 版 96 題都允許多降 4 mm，92 題進入後續抓放。沒有一題真正用到這 4 mm。因此 A 和 B 的原判定相差 3 題，不能解讀成多降 4 mm 的效果。[分批紀錄與第 70 題命令](evidence/seven-case70-audit.json)

**9322 第 70 題。** A、B 與 G4 的前 440 步命令和量測一致，前視影像仍有差異。A、B 因接近綠橋的間隙不足而中止。G4 拒絕 −18.5 mm 的候選抓點，改用 −19.0 mm，總下降量 1 mm，於第 1,177 步成功。G2 在第一步已經與這三者不同，最後以 −18.5 mm 通過。這一題可以核對重試抓點的過程，但不能隔離單一改動的效果。


G4 在開發題全數放妥，8 題末段線速超標。原判定從 A 的 85/96 升至 88/96，逐題看是 6 題改善、3 題退步。G2 和 G4 同為 88/96，G4 多通過 9322 第 58 題，卻少通過第 77 題。兩版有 65 題的全程命令相同。這份模型沒有一題觸發 G4 的指墊平移，無法用分數差評估該修正的效果。


**9322 第 58 題。** 七筆模型下，G2 沒有完成視覺交接。G4 第 1,177 步通過，但這一回合沒有啟用指墊平移。兩版起始物理量相同，第一步命令已略有差異，到第 236 步紅頂傾角相差約 12°。55 筆模型同題在前 236 步命令一致，第 237 步才開始改動。兩組紀錄支持的解釋不同。

**9323 第 62 與 77 題。** B 比 A 多完成第 62 題，卻在 77 沒有交接。兩版都放妥 23 題，實際失敗的位置不同。G2 和 G4 均放妥 24 題，當中 61、64、71 因線速未過而逾時。這也是保留逐題配對表的原因。

## 從逐題表重算

在專案根目錄執行下列指令，可用每個版本的 96 列重算四版統計。逐步命令與影像的原始稽核另見[完整方法](house-grasp-review.md#整合版實測)。

```sh
python -B -m scripts.diagnostics.house_righting.compare_55 --demos 7 --require-g4 --from-cases docs/advanced-level/evidence/advanced7-cases.csv --out outputs/advanced/check-7
```
