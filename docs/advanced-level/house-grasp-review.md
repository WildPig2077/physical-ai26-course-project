# 紅頂小房子｜抓取改進的獨立複測

[交接](../../HANDOFF.md) · [七筆示範的重建](house-local-rebuild.md) · [固定高度試驗](house-grasp-candidate.md) · [原 96 題](house-side-recovery.md)

**擴大搜尋後，第 62 題能成屋。第 70 題改試下一個抓點後也能成屋，但左指碰到桌面兩步。**
兩題失敗的原因和對策不同。課程 §2.2、§6.4 要求自訂任務與改進評估。下列種子、解法和驗收標準由本組設定。

## 先辨認兩個模型

- 組員的七筆 v4（`8437a65b151e`）已完成固定朝向的直立開發題 20/20。側倒 9322 第 68–71 題兩個判定均由 3/4 提高到 4/4，9323 第 60–63 題在交接時只有對照。原始權重未隨 PR 發布。
- 本次用原來的 **55 筆 v4**（`db42e1aff668`）做獨立驗證。凍結 [#78 對照](https://github.com/WildPig2077/physical-ai26-course-project/commit/e3c20af80bba54a9c29dbac65a594bc957a1864b) 和 [#79 固定高度](https://github.com/WildPig2077/physical-ai26-course-project/commit/2ef8787c18355e16c3f1954cdd7a1741c84edda0)。模型保持相同，兩版皆用雙相機 30 Hz、物理 60 Hz、上限 1,200 步和同一份成功判定。每批從新程序開始並按題號順序執行。

## Windows 上的兩組四題

Isaac Sim 5.1.0、D3D12、RTX 5070 Ti Laptop。每行有四個已曝光的擺位，各跑兩版。
承重要求最後 30 步持續對齊、撤手、屋頂由橋支撐且橋由桌面支撐。原判定另含速度條件，兩者[各自檢查](house-side-recovery.md)。所有拒絕和逾時均保留。

| 本組實測，對照 → #79 額外下降 4 mm | 承重完成 | 原判定 | 前 440 步命令、物理量皆相同 | 逐題證據 |
|---|---:|---:|---:|---|
| 9323 第 60–63 題 | 3/4 → 4/4 | 2/4 → 3/4 | 2/4 | [逐題](evidence/target55-9323.csv) · [摘要](evidence/target55-9323-summary.json) |
| 9322 第 68–71 題 | 3/4 → 3/4 | 3/4 → 3/4 | 4/4 | [逐題](evidence/target55-9322.csv) · [摘要](evidence/target55-9322-summary.json) |

**9323 第 62 題**在原 64 組搜尋中就找到抓姿，實際額外下降為 0 mm。屋頂最大抬升 176.61 mm，持續閉爪 428 步中有 424 步兩指同時接觸，未在持續閉爪前碰頂。第 61 題兩版都已承重，只有速度未通過。第 62、63 題前段軌跡有差異，因此只報配對結果，不能把改善歸因於降低高度。

**9322 第 70 題**兩版均在第 440 步拒絕，沒有實際閉爪。以該步同一份影像和關節重算，第一個沿脊偏移 18.5 mm 的候選在原下降量下有 5.566 mm 橋面淨空，加深後只剩 5.346 mm，未達 5.5 mm。固定抓姿試驗按設計就此結束。下一個 19.0 mm 候選在相同額外下降量和提前閉爪後預估有 5.722 mm。後一個數字只代表幾何規劃。

## 第一個降爪點失敗後，繼續檢查剩下的抓點

**本組試驗。** `--retry-ridge` 預設關閉。只有在原始規劃單獨因靠近橋被拒，且既有抓法都不可行時才用到。保留 18.5、19.0、19.5 mm 三個既有偏移量。第一個通過張爪檢查的點，若在指定高度無解、改變腕向或閉爪時序、加深後或提前閉爪後淨空不足，繼續檢查下一個點。仍要求橋面淨空至少 5.5 mm，屋頂和桌面沿用原要求。全部不合格就保持拒絕。只在執行前規劃，未用模擬真值、種子或前一次結果挑選。

**Windows 實測。** 使用相同 55 筆權重、9322 第 68–71 題、相同額外下降 4 mm。固定第一點的 #79 對照是上一表同一批。開啟重試後，持續承重和原判定均從 **3/4 提高到 4/4**。[逐題](evidence/retry55-9322.csv) · [摘要](evidence/retry55-9322-summary.json)。兩批四題的起步物理量均相同，前三題的前 440 步命令和物理量也相同。四題在第 440 步的前視像素均有差異，不主張影像逐位元相同。

- 第 70 題在 18.5 mm 處被拒，19.0 mm 處通過，總下降 5.0 mm，名義橋面淨空 5.722 mm。第 652 步開始持續閉爪，第 655 步首次碰頂，429 步中有 423 步雙指接觸，最高抬升 176.56 mm。第 1,178 步通過，末段屋頂峰值線速 13.44 mm/s。
- **保留接觸異常。** 第 649、650 步左指接觸桌面，峰值 3.053 N。名義軌跡的桌面最小淨空有 10.871 mm，實際追蹤仍可能偏低。使用 [接觸分類](../../scripts/diagnostics/house_righting/strict_contacts.py) 的 `v4_table` 欄位核對。原判定保留，未將該軌跡列為無碰撞示範。另比較較淺的抓取。

## 如何重算

使用兩個可信的凍結程式目錄，各自核對來源、預定影像、感測、命令與完整批次摘要。下例目錄為代稱，原始封包和權重由組內保管。兩個版本分別執行 `scripts.diagnostics.house_righting.rollout`，共用 `--kind vision --raise-mm 3 --gate-trim --recovery --refined-handoff --headless --enable_cameras --device cuda:0`、權重目錄、種子和題號，各自提供新輸出目錄。僅候選加 `--ridge-extra-drop-mm 4`。Windows 另依[啟動說明](house-local-rebuild.md)設定 D3D12。

```bash
python -B -m scripts.analysis.house_grasp_pairs \
  --control-code ../advanced-78-frozen --candidate-code ../advanced-79-frozen \
  --control outputs/advanced/grasp-review/win78p23 \
  --candidate outputs/advanced/grasp-review/win79p23 \
  --pilot-seed 9323 --indices 60 61 62 63 --ridge-extra-drop-mm 4 \
  --model-dir outputs/advanced/improve/vision/v4 --out outputs/paired-9323.csv
```

9322 換成對應的兩個資料夾、種子及題號 68–71。非歷史模型在執行和稽核兩端都要帶相同的 `--model-sha256`。配對以批次種子、家族、題號與順序為準，起步、命令、量測及影像是否完全一致另列，不能用來剔除失敗。目錄必須指向相符的可信程式版本，請勿在原始結果目錄內執行程式。

要隔離抓點重試，兩端都用 `--ridge-extra-drop-mm 4`，只有新程式加 `--retry-ridge`。用 #79 作為 `--control-code`，重試版作為 `--candidate-code`，配對工具另外加 `--control-drop-mm 4 --retry-ridge`。稽核會重算規劃、影像、命令與量測，並核對重試選項及各點拒絕原因。
