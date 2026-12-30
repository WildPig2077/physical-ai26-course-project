# Physical AI｜換個位置，機械手臂還能放對嗎？

**[線上比較 24 組倒向](docs/showcase/directions.md)**　·　[下載互動版 · HTML](https://github.com/WildPig2077/physical-ai26-course-project/releases/download/showcase-20261230/explore.html)　·　[英文報告 · 15 頁](docs/report/report.pdf)　·　[模型與資料](docs/project-resources.md)　·　[重現方法](#重現與協作)　·　[交接](HANDOFF.md)

我們在 Isaac Sim 5.1.0 讓 Franka Panda 做兩件事。先學會把三顆積木收進盒子，再試著把紅色屋頂放上綠橋。**把物件和目的地分開移動，才看得出手臂在跟著什麼走。**

| [Entry　把三顆積木放進盒子](#entry-level) | [Advanced　把屋頂放穩再撤手](#advanced-level) |
|:---|:---|
| [![前視相機實測，依序收好藍色圓柱、綠橋和紅色三角柱](docs/showcase/media/entry.webp)](#視覺對照) | [![直立的紅頂從桌上被夾起、對準綠橋，開爪後仍穩定](docs/showcase/media/advanced.webp)](#advanced-level) |
| **[50 / 50](docs/entry-level/blockil/public50.csv)**　課程公開設定，積木起點改變<br>三顆的原點同時進入盒內，完成時間中位數 **25.37 秒**。 | **[30 / 30](docs/advanced-level/evidence/heldout-v4-episodes.csv)**　本組直立保留集，位置改變、朝向固定<br>紅頂撤手後穩定半秒，完成時間中位數 **12.30 秒**。 |

[實測影像來源與靜態圖](docs/showcase/media/SOURCE.md)　左為獨立展示回合，3 倍速。右為保留集第 0 回合，1.4 倍速。表內為模擬時間，兩個任務的判分不同。

**直接在 GitHub 看**　點動畫跳到實驗，或選擇[移盒的 54 組末幀](#收納盒位置實驗)、[同一起點換倒向](docs/showcase/directions.md)、[扶正失敗的 8 題](#側倒的屋頂)。

**要暫停影片或切換判定**　下載後用瀏覽器開啟 `explore.html`（6.7 MB）。[離線版使用說明](docs/showcase/README.md) · [版本附件](https://github.com/WildPig2077/physical-ai26-course-project/releases/tag/showcase-20261230)

## 把條件換掉，結果怎麼變？

| 實驗 | 實測結果 | 我們能下的結論 |
|:---|:---|:---|
| [移除積木的位置資訊](#視覺對照) | **12/12 → 3/12** | 同一份模型、同一批起點，位置特徵讓手臂多完成 9 題。 |
| [把收納盒平移 60 mm](#收納盒位置實驗) | 開爪位置只移了 **0.229 mm** | 手臂能容忍盒子移動，但開爪位置幾乎不變。 |
| [讓紅頂一開始就側倒](#側倒的屋頂) | 開發題 **86 → 90／96**<br>新題 **40 → 40／48** | 開發題淨增 4 題（新增 7 題、退步 3 題）。新擺位通過的 40 題完全相同。 |

<details>
<summary><b>哪些動作是從示範學到的？哪些靠程式控制？</b></summary>

| 任務 | 從示範學到 | 由我們設定或計算 |
|---|---|---|
| [積木入盒 · BlockIL v1](scripts/blockil/policy.py) | 用 10 筆示範學習如何依積木的影像位置調整各步關節命令。 | 以顏色與亮度找中心。抓取順序、開合時機固定，模型未使用盒子位置。 |
| [直立堆疊 · VisualIL v4](scripts/advanced/house_visual_il.py) | 用 55 筆示範學習紅頂、綠橋的影像位置與抓放目標之間的關係，以及沿途關節調整量。 | 從起步前視影像判斷位置。抓放期間依預測軌跡運動。 |
| [轉向與扶正](scripts/diagnostics/house_righting/rollout.py) | 沿用學到的參考軌跡、位移增益和開合時序。 | 以[幾何方法](scripts/diagnostics/house_yaw_commands.py)估計位置與旋轉。側倒時加入推動、碰撞間隙和第 440 步再觀察，符合條件才接續抓放。 |

本組用模仿學習搭配幾何與控制規則，沒有使用強化學習訓練扶正動作。結果來自模擬器，未在實體手臂上測試。

</details>

## Advanced Level

**自訂任務｜紅頂小房子**　綠橋就是放置目標。成功要在 20 秒內對齊、開爪、撤手，兩件積木的線速都低於 15 mm/s，連續維持 30 個物理步。另用接觸力確認屋頂由橋支撐、橋由桌面支撐。[判定細節](docs/advanced-level/house-assembly-protocol.md) · [重現清單](docs/advanced-level/reproducibility-checklist.md)

<details>
<summary><b>直立保留集 30/30</b>　紅頂一開始都在橋的右邊嗎？</summary>

訓練的 55 份示範裡，紅頂都在綠橋右邊。測試前先固定模型，再改變兩件積木的起點。右側 9/9、左側 9/9、對角 6/6、範圍外 6/6，成功時的平面中心誤差中位數為 5.646 mm。兩個位置格網都有示範覆蓋的 11 題和至少一個格網未覆蓋的 19 題都通過。

這 30 題固定朝向。先前中斷的另一批 17/18 另列，沒有拼入本次成績。[保留集設計](docs/advanced-level/house-heldout-v4.md) · [中斷與重跑比較](docs/advanced-level/evidence/heldout-v4-overlap.json)

</details>

### 側倒的屋頂

| ① 三角形端面貼桌 | ② 用指尖推動 | ③ 撤手後重新觀察 | ④ 夾起、放上綠橋 |
|:---:|:---:|:---:|:---:|
| ![前視，紅頂側倒](docs/advanced-level/evidence/e-side.png) | ![腕部視角，指尖推動紅頂](docs/advanced-level/evidence/e-turn.png) | ![前視，第 440 步檢查是否直立](docs/advanced-level/evidence/e-upright.png) | ![屋頂就位，夾爪撤離](docs/advanced-level/evidence/e-stack.png) |

四張畫面來自[本機校準例 54](docs/advanced-level/house-righting.md)，用來說明動作。該例另有放手高度修正，未列入下表。

| 55 筆示範的同一份模型 | A 原版 | G4 改良版 | 差異 |
|:---|---:|---:|---:|
| 開發題，已放妥且撤手 | 90/96 | **96/96** | +6 題 |
| 開發題，再要求線速達標 | 86/96 | **90/96** | +4 題 |
| [新擺位](docs/advanced-level/house-side-transfer.md)，沿用含線速的判定 | 40/48 | **40/48** | 0 題 |

**為什麼 96 次都放妥，還是只算 90 次成功？** 有 6 次屋頂已經受到支撐，但末段速度超過門檻。我們保留這些失敗。新測試則先固定 24 個擺位，每個都測兩個倒向。A 和 G4 在同樣的 8 題失敗，其中 6 題連推動都沒開始。

<details>
<summary><b>只換一個倒向，結果會不同嗎？</b>　點開看同一個起點的兩次操作</summary>

固定紅頂與綠橋的平面位置和朝向，改用紅頂的另一個三角端面著地。**比較第二排最右一格**，兩次都在第 440 步重新觀察。左邊仍然側倒，右邊已直立，手臂才接著抓放。

<table>
<tr><th width="50%">9324-68 · −90° · 推後仍側倒</th><th width="50%">9324-69 · +90° · 扶正並完成堆疊</th></tr>
<tr>
<td valign="top"><a href="docs/showcase/media/strips/9324-68.webp"><img src="docs/showcase/media/strips/9324-68.webp" alt="9324-68，六張前視影像"></a></td>
<td valign="top"><a href="docs/showcase/media/strips/9324-69.webp"><img src="docs/showcase/media/strips/9324-69.webp" alt="9324-69，八張前視影像"></a></td>
</tr>
</table>

G4 在 24 組起點中，[6 組只有一個倒向成功](docs/showcase/directions.md#只有一邊通過)、[1 組都沒能起推](docs/showcase/directions.md#兩邊都沒能起推)、[17 組兩邊都成功](docs/showcase/directions.md#兩邊都通過)。圖中取樣時間不等，右欄最後一格早於終局，成功依[物理紀錄](docs/advanced-level/evidence/transfer55-a-g4-9324-9325.csv)判定。

</details>

<details>
<summary><b>看 8 題失敗與 2 題接觸</b>　點題號看起步影像，點右欄看動作後的畫面</summary>

| 失敗發生在哪裡 | G4 起步前視相機 | 判讀 |
|---|---|---|
| 規劃沒有通過 | [9324-67](docs/showcase/media/transfer/9324-67-step0000.jpg)、[9325-56](docs/showcase/media/transfer/9325-56-step0000.jpg) | 預估淨空不足 5 mm。 |
| 接近後無法起推 | [9324-72](docs/showcase/media/transfer/9324-72-step0000.jpg)、[9324-73](docs/showcase/media/transfer/9324-73-step0000.jpg)、[9325-60](docs/showcase/media/transfer/9325-60-step0000.jpg)、[9325-66](docs/showcase/media/transfer/9325-66-step0000.jpg) | 手掌軸誤差曾超過 2 mm。 |
| 推過仍然側倒 | [9324-68](docs/showcase/media/transfer/9324-68-step0000.jpg) | [第 440 步](docs/showcase/media/transfer/9324-68-step0440.jpg)仍傾斜約 90°。 |
| 屋頂放偏 | [9324-56](docs/showcase/media/transfer/9324-56-step0000.jpg) | [第 1,200 步](docs/showcase/media/transfer/9324-56-step1200.jpg)已承重，卻偏了 16.32 mm，超過 15 mm。 |

| 9324-56 起步 | 屋頂有支撐，位置仍超標 |
|---|---|
| ![起步紅頂倒臥](docs/showcase/media/transfer/9324-56-step0000.jpg) | ![第 1200 步屋頂在橋上但沒有居中](docs/showcase/media/transfer/9324-56-step1200.jpg) |

另有兩題通過，但曾經碰橋。[9324-65](docs/showcase/media/transfer/9324-65-step0662.jpg) 右指峰值 0.587 N，[9325-68](docs/showcase/media/transfer/9325-68-step0662.jpg) 左指峰值 0.710 N。兩張圖都是**接觸結束後**的第一張存檔，接觸力取自[物理紀錄](docs/advanced-level/evidence/transfer55-diagnostics.csv)。[14 張圖與時間對照](docs/showcase/media/transfer/SOURCE.md) · [全部 48 題的 371 張前視存檔](docs/showcase/media/strips/SOURCE.md)

</details>

<details>
<summary><b>逐題比較四個控制版本</b>　換一份模型後，同樣的修正還有效嗎？</summary>

A 是基準。B 擴大抓點搜尋，允許額外下降 4 mm。G2 能重新選抓點和依畫面調整推動。G4 在轉動受阻時還能平移指墊。每列都固定一份視覺模型，在同一批 96 題上改變控制版本。下表採用含線速的原判定。

| 模型 | A | B | G2 | G4 |
|---|---:|---:|---:|---:|
| [55 筆示範](docs/advanced-level/house-grasp-review.md#整合版實測) | 86 | 87 | 90 | 90 |
| [7 筆獨立重建](docs/advanced-level/house-seven-recheck.md) | 85 | 82 | 88 | 88 |

![55 筆模型逐題結果，綠圓通過，黃菱形僅線速未過，紅叉未放妥，外圈為碰桌](docs/advanced-level/evidence/side-results-55.svg)

55 筆模型只有 [9322-58](docs/advanced-level/house-grasp-review.md#第-58-題的定向對照) 觸發平移，指墊移動 6.436 mm 後翻正。G4 比 G2 多通過兩題，也少通過兩題。新擺位中沒有觸發平移。

![7 筆模型逐題結果，四個版本各 96 題](docs/advanced-level/evidence/side-results-7.svg)

7 筆模型通過同一題時也沒有觸發平移，B 在 96 題裡[從未下達額外下降 4 mm 的命令](docs/advanced-level/evidence/seven-case70-audit.json)。兩份模型的示範和擬合程式都不同，無法單獨判斷示範數量的影響。

[55 筆逐題表](docs/advanced-level/evidence/advanced55-cases.csv) · [7 筆逐題表](docs/advanced-level/evidence/advanced7-cases.csv) · [新擺位 A 與 G4 配對](docs/advanced-level/evidence/transfer55-a-g4-9324-9325.csv) · [跨平台複測](docs/advanced-level/evidence/g2-platform-pairs.csv)

</details>

<details>
<summary><b>歷史成績中為什麼還有 89/96？</b></summary>

[較早版本](docs/advanced-level/house-side-recovery.md)也使用 96 題開發情境，從 79 題放妥改善到 89 題，含線速的判定從 75 題升至 85 題。上方的 A、B、G2、G4 為後續重測，各版本分母獨立。這些回合沒有合計成新的總分。

</details>

<details>
<summary><b>兩件都轉向</b>　48 個開發擺位完成 47 題，為何還要另測 21 題？</summary>

![示範的紅頂都在橋右側，雙旋轉開發組涵蓋左右兩側，仍有 21 格未測](docs/advanced-level/evidence/d-coverage.png)

[原本 48 個家族](docs/advanced-level/house-xy-yaw-d-seeds.md)平均分布在六種轉角範圍內，配合相對位置後卻只出現 27 種組合。每個空格取第一個符合條件的新家族，[原前視策略另完成 20/21 題](docs/advanced-level/house-xy-yaw-gaps.md)。唯一逾時題已有支撐，但紅頂線速每隔一步就超標。

</details>

[判分與重現](docs/advanced-level/house-assembly-protocol.md) · [示範如何轉成動作](docs/advanced-level/house-visual-il.md) · [接觸、追蹤與 RL 的研究依據](docs/advanced-level/house-manipulation-literature.md)

## Entry Level

**課程任務｜三顆積木入盒**　BlockIL v1 在課程公開場景的 50 個擺位全部完成。使用本組的 [NPZ 模型載入程式](scripts/blockil/run_public.py)，沿用課程的[任務與入盒判定](eval/toy_blocks_collection_eval.py)。課程私測成績未知。

[Entry 英文報告 PDF](docs/entry-level/report.pdf)　·　[示範與訓練](#示範與訓練)　·　[重現程式](scripts/blockil/README.md)　·　[工程索引](docs/entry-level/README.md)

<details>
<summary><b>跟著夾爪看完整回合</b>　左邊是模型使用的前視影像，右邊是腕部相機</summary>

![實際自主抓取回合，左側前視相機，右側腕部相機。依序搬運藍色圓柱、綠色橋形積木、紅色三角柱。](docs/entry-level/blockil/rollout.webp)

**左｜前視，模型輸入**　　**右｜腕部，觀察用**　　Isaac Sim 5.1.0 · 約 2.67 倍速 · 展示回合 seed 9182

</details>

<details>
<summary><b>50/50 如何計算？</b>　查看兩批種子、成功條件與限制</summary>

![公開場景 50 回合全數成功，每回合 1522 步，中位數 25.37 模擬秒。訓練資料為 10 筆示範。](docs/entry-level/blockil/public.svg)

[公開評測程式](eval/toy_blocks_collection_eval.py)在 60 秒內第一次偵測到三顆積木的根節點同時進入盒內指定範圍，就結束該回合。盒內範圍隨盒子移動。達標時最後一顆可能還在移動。

| 固定模型 v1 | 不重複擺位 | 完成 | 逾時 | 成功回合中位時間 |
|---|---:|---:|---:|---:|
| seed 271828 | 25 | 25 | 0 | 25.37 秒 |
| seed 314159 | 25 | 25 | 0 | 25.37 秒 |

兩批各自平行執行 25 個環境，所有成功都在第 1,522 步，按 60 Hz 換算模擬時間。使用原版公開任務及本組的模型載入程式。這 50 回合排除了開發對照、展示及移盒診斷。若假設各回合獨立且成功機率相同，Wilson 95% 區間為 92.9%–100%。私有測資成績仍未知。

[查看 50 回合明細](docs/entry-level/blockil/public50.csv) · [查看單回合六個時刻](docs/entry-level/blockil/sequence.jpg)

</details>

### 視覺對照

**積木換了位置，依照影像調整抓取動作有多大幫助？**

我們讓同一個 v1 模型在 12 組擺位各跑兩次。每組的光照、指令、模型權重和夾爪開合時機都相同。

- **使用積木位置資訊**時，模型從前視影像找出積木中心，依照它在畫面中的位置調整抓取軌跡。
- **不使用積木位置資訊**時，相機照常拍攝，程式也照常找出積木中心，但在預測動作前會將標準化座標及其衍生特徵全部設為零。每組擺位因此都執行相同的關節命令。

**使用位置資訊時，v1 完成 12/12 回合（100%），不使用時只完成 3/12 回合（25%）。** 在這批擺位中，依照積木位置調整抓取讓手臂多完成了 9 個回合。圖中第二列另列使用 24 筆示範訓練的 v2，供比較。

![每欄是同一組擺位。比較第一列和第三列，v1 使用積木位置資訊時全部成功，不使用時只有 01、09、11 成功。第二列是增加示範後的 v2。](docs/entry-level/blockil/vision.svg)

<details>
<summary><b>展開場景 00 的兩次抓取</b>　為什麼同樣閉爪三次，只有一次把三顆都放進盒子？</summary>

**使用積木位置資訊**　藍、綠、紅依序入盒，第 1,522 步完成（25.37 秒）。

![v1 在開發場景 00 的六個時刻](docs/entry-level/blockil/with-xy.jpg)

**不使用積木位置資訊**　照常執行三次閉爪，60 秒後只有紅色三角柱入盒。兩張圖分別平均取樣至達標與逾時，對照時請讀各格的時間。

![同一擺位下，固定的抓取軌跡只讓紅色積木入盒](docs/entry-level/blockil/without-xy.jpg)

[12 組配對結果](docs/entry-level/blockil/paired12.csv) · [模型程式](scripts/blockil/policy.py)

</details>

<details>
<summary><b>模型怎麼決定抓哪裡？</b>　展開看三次視覺更新</summary>

教師用模擬器的積木座標產生示範。學生在每次抓取前從四幀前視影像估計目標中心，取中位數，再用嶺回歸預測各時間步的七軸絕對角度和夾爪命令。執行時看不到模擬器的物件座標。

| 目標 | 前視 RGB 資料列，從 0 起算 | 首次放開命令，從 1 起算 |
|---|---|---:|
| 藍色圓柱 | 22、26、30、34 | 469 |
| 綠色橋形積木 | 526、536、546、556 | 993 |
| 紅色三角柱 | 1048、1058、1068、1078 | 1517 |

抓取順序和節奏固定。兩次更新之間以開迴路執行，沒有失手重抓機制。這套策略仰賴相機幾何、顏色和示範的時序一致。

</details>

### 收納盒位置實驗

**盒子平移 60 mm，夾爪開爪位置只改變了 0.229 mm。** 這是 24 回合、72 次開爪相對配對原位的水平位移中位數。實驗支持模型能容忍這些偏移，還不能證明它會追蹤盒子。

我們重用第一批的前六組積木排列，各測九個盒子起點。54 次都曾三顆入盒，其中 52 次在末段穩定。**點下方任一數字**，查看該回合最後一幀的前視與腕部影像。欄位是位移方向與公分數，數字是最後半秒中三顆積木相對末步的最大位移（mm）。⚠ 標出兩次未達穩定門檻的回合。

| 排列 | 原位 | X−3 | X+3 | Y−3 | Y+3 | X−6 | X+6 | Y−6 | Y+6 |
|:--|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A | **[6.43](docs/entry-level/blockil/views/A-center.jpg)** ⚠ | [0.15](docs/entry-level/blockil/views/A-x-minus3.jpg) | **[9.95](docs/entry-level/blockil/views/A-x-plus3.jpg)** ⚠ | [0.37](docs/entry-level/blockil/views/A-y-minus3.jpg) | [0.12](docs/entry-level/blockil/views/A-y-plus3.jpg) | [1.56](docs/entry-level/blockil/views/A-x-minus6.jpg) | [0.09](docs/entry-level/blockil/views/A-x-plus6.jpg) | [0.56](docs/entry-level/blockil/views/A-y-minus6.jpg) | [0.22](docs/entry-level/blockil/views/A-y-plus6.jpg) |
| B | [0.38](docs/entry-level/blockil/views/B-center.jpg) | [0.20](docs/entry-level/blockil/views/B-x-minus3.jpg) | [0.18](docs/entry-level/blockil/views/B-x-plus3.jpg) | [0.15](docs/entry-level/blockil/views/B-y-minus3.jpg) | [0.01](docs/entry-level/blockil/views/B-y-plus3.jpg) | [0.01](docs/entry-level/blockil/views/B-x-minus6.jpg) | [0.03](docs/entry-level/blockil/views/B-x-plus6.jpg) | [0.46](docs/entry-level/blockil/views/B-y-minus6.jpg) | [＜0.01](docs/entry-level/blockil/views/B-y-plus6.jpg) |
| C | [0.19](docs/entry-level/blockil/views/C-center.jpg) | [0.13](docs/entry-level/blockil/views/C-x-minus3.jpg) | [0.06](docs/entry-level/blockil/views/C-x-plus3.jpg) | [0.38](docs/entry-level/blockil/views/C-y-minus3.jpg) | [0.17](docs/entry-level/blockil/views/C-y-plus3.jpg) | [0.16](docs/entry-level/blockil/views/C-x-minus6.jpg) | [0.36](docs/entry-level/blockil/views/C-x-plus6.jpg) | [0.31](docs/entry-level/blockil/views/C-y-minus6.jpg) | [0.48](docs/entry-level/blockil/views/C-y-plus6.jpg) |
| D | [0.14](docs/entry-level/blockil/views/D-center.jpg) | [0.11](docs/entry-level/blockil/views/D-x-minus3.jpg) | [0.20](docs/entry-level/blockil/views/D-x-plus3.jpg) | [0.13](docs/entry-level/blockil/views/D-y-minus3.jpg) | [0.01](docs/entry-level/blockil/views/D-y-plus3.jpg) | [1.80](docs/entry-level/blockil/views/D-x-minus6.jpg) | [0.21](docs/entry-level/blockil/views/D-x-plus6.jpg) | [0.08](docs/entry-level/blockil/views/D-y-minus6.jpg) | [0.14](docs/entry-level/blockil/views/D-y-plus6.jpg) |
| E | [0.02](docs/entry-level/blockil/views/E-center.jpg) | [0.06](docs/entry-level/blockil/views/E-x-minus3.jpg) | [0.04](docs/entry-level/blockil/views/E-x-plus3.jpg) | [0.02](docs/entry-level/blockil/views/E-y-minus3.jpg) | [1.11](docs/entry-level/blockil/views/E-y-plus3.jpg) | [0.29](docs/entry-level/blockil/views/E-x-minus6.jpg) | [0.19](docs/entry-level/blockil/views/E-x-plus6.jpg) | [0.13](docs/entry-level/blockil/views/E-y-minus6.jpg) | [1.85](docs/entry-level/blockil/views/E-y-plus6.jpg) |
| F | [0.01](docs/entry-level/blockil/views/F-center.jpg) | [0.19](docs/entry-level/blockil/views/F-x-minus3.jpg) | [0.27](docs/entry-level/blockil/views/F-x-plus3.jpg) | [0.71](docs/entry-level/blockil/views/F-y-minus3.jpg) | [0.18](docs/entry-level/blockil/views/F-y-plus3.jpg) | [0.09](docs/entry-level/blockil/views/F-x-minus6.jpg) | [0.17](docs/entry-level/blockil/views/F-x-plus6.jpg) | [0.04](docs/entry-level/blockil/views/F-y-minus6.jpg) | [0.33](docs/entry-level/blockil/views/F-y-plus6.jpg) |

<details>
<summary><b>為什麼 54 次都入盒，只有 52 次通過穩定檢查？</b>　查看排列 A 最後半秒</summary>

關閉達標自動重設，讓機器手臂跑到第 1,615 步。54 回合都在第 1,522 步達到三顆入盒，最後 30 步也都留在盒中。本組另要求最後 30 步維持開爪命令、兩指各張開至少 39 mm，且每顆積木相對最終位置的最大三維位移都小於 2 mm。

![排列 A 的紅色三角柱在最後 30 步的位移。原位最大 6.43 mm，X 正向 3 cm 最大 9.95 mm，X 正向 6 cm 最大 0.06 mm。](docs/entry-level/blockil/settling.svg)

兩次超標都發生在排列 A 的紅色三角柱。比較 [原位](docs/entry-level/blockil/views/A-center.jpg)、[X +3 cm](docs/entry-level/blockil/views/A-x-plus3.jpg) 和 [X +6 cm](docs/entry-level/blockil/views/A-x-plus6.jpg) 可以看出，僅看終點照片會漏掉放手後的移動。

| 盒子偏移 | 曾三顆入盒 | 末段穩定且開爪 | 開爪位置變化中位數 |
|---|---:|---:|---:|
| 原位 | 6/6 | 5/6 | 對照組 |
| 四向 3 cm | 24/24 | 23/24 | 0.256 mm |
| 四向 6 cm | 24/24 | 24/24 | 0.229 mm |

開爪位置取開爪命令生效當步結束後的雙指連桿原點中點，與同積木、同排列的原位比較。這 54 回合只有六組不同排列，和公開場景的 50 回合分開報告。

[每回合讀值](docs/entry-level/blockil/box54.csv) · [紅色三角柱逐步位移](docs/entry-level/blockil/red-prism.csv)

</details>

### 示範與訓練

<details>
<summary><b>從 10 筆增至 24 筆，哪些位置補到了？</b>　查看位置覆蓋圖</summary>

共保留 37 筆不同示範，含鍵盤操作 11 筆、自製教師 26 筆、官方狀態機 0 筆。程序教師保留兩筆作開發驗證。v1 使用其餘示範中的 10 筆，v2 加入 14 筆，兩版共用相同開發集。

![綠、藍、紅三顆積木的起點格數，粗網格從 9/12 提升至 12/12。](docs/entry-level/blockil/coverage.svg)

以每顆積木第一筆位置分格。上圖粗網格每格寬 4 cm，至少兩筆。v1 缺少藍色右下與紅色上方兩格。v2 補齊粗網格，但在 2 cm、每格至少五筆的細網格上仍只有 1/27 格達標。兩種密度都是本組自訂，官方公開測試位置為各中心 X、Y 各 ±3 cm。

在 v1 的粗網格中，三顆起點格都達標的測試完成 24/24，其餘完成 26/26。細網格沒有三顆都達標的回合，因此無法估計該組成功率。所有測試起點仍在公開範圍內。

[分格計數](docs/entry-level/blockil/coverage.csv) · [粗網格規格](scripts/blockil/teacher.ttl) · [細網格規格](scripts/blockil/public.ttl)

</details>

<details>
<summary><b>為什麼選 v1？</b>　查看 ACT 訓練曲線與嶺回歸選參</summary>

兩個 ACT 模型各訓練 2,000 次更新。即使訓練損失下降，在 seed 42 的兩個共同開發場景中，鍵盤版與教師版都完成 0/2，v1 完成 2/2。樣本不足以判定 ACT 在其他任務的表現。

![ACT 兩組訓練的每批損失與 100 次更新移動平均](docs/entry-level/blockil/act-loss.png)

BlockIL 直接求解回歸係數。圖中每一點代表一個正則化強度，星號為留一擺位交叉驗證選出的設定。

![三種積木的訓練誤差與交叉驗證選參](docs/entry-level/blockil/v1-loss.png)

擴充資料後，兩個保留擺位的七軸目標平均絕對誤差從 0.10845° 降到 0.03955°。兩版在 12 個配對場景皆完成，還看不出成功率差距。公開場景的兩批 25 回合使用同一份凍結的 v1。

</details>

## 重現與協作

[兩階段報告重算](docs/report/README.md) · [取得示範和權重](docs/project-resources.md) · [Advanced 重現清單](docs/advanced-level/reproducibility-checklist.md) · [專案交接](HANDOFF.md) · [課程框架](#course-framework)

[BlockIL 訓練與推論](scripts/blockil/README.md) · [Entry 報告（去識別版）](docs/entry-level/report.pdf) · [組內 Hugging Face 報告（需權限）](https://huggingface.co/physical-ai26-course-project/physical-ai26-course-project/blob/main/docs/entry-level/report.pdf)

[組內示範與三份權重](docs/project-resources.md)已存入私有 Hugging Face，下載後逐檔核對。程式、資料與報告需有讀取權限。

<details>
<summary><b>小組工作索引與工程驗證</b></summary>

#### 分工與進度

[文件總覽](docs/README.md) · [依工作找文件](docs/entry-level/README.md#依工作找文件) · [雙人進度圖](docs/entry-level/progress/physical-ai-execution-plan.md) · [驗收細項](docs/entry-level/tasks.md) · [驗收問題](docs/entry-level/progress/physical-ai-execution-explained.md) · [協作規則](AGENTS.md)

示範端負責場景取樣、錄製、教師最佳化與位置覆蓋。學生端負責工程對齊、資料回讀、模型訓練及評測。雙方依[逐次紀錄](docs/entry-level/attempt-record-contract.md)、[驗收矩陣](docs/entry-level/validation-matrix.md)和 [Ground Truth 規格](docs/entry-level/ground-truth-collection.md)交接。正式驗收仍按各項合併紀錄與證據分別追蹤。

#### 環境與工程驗證

- [課程安裝指南](docs/getting_started.md) · [本機環境盤點](docs/entry-level/execution-readiness.md) · [整合矩陣](docs/entry-level/integration-matrix.md)
- [工程對齊](docs/entry-level/engineering-alignment.md) · [入盒判定](docs/entry-level/toy-blocks-success.md) · [橋形碰撞](docs/entry-level/bridge-collision.md) · [關節阻尼](docs/entry-level/damping-replay.md) · [RMPflow 避牆](docs/entry-level/rmpflow-wall-test.md)
- [位置取樣](docs/entry-level/position-sampling-proposal.md) · [速度、成功率、流暢度與動態適應實驗設計](docs/entry-level/experiment-protocol.md)

</details>

---

## Course framework

This repository provides a simulation-based learning framework for robot manipulation, covering three pick-and-place tasks. It includes tools for recording demonstrations in Isaac Lab using a provided state machine or keyboard teleoperation, verifying collected datasets, training imitation-learning policies with LeRobot, and evaluating trained policies using a provided rollout script.

> **Platform:** Linux with an NVIDIA GPU. Simulation runs on the host in the
> simulator environment (`make install-sim`, `make launch-sim`), or optionally
> in a Docker container; training and data verification run in the general
> environment.

**Start here: [Getting Started](docs/getting_started.md).** It walks through
the whole pipeline (setup, recording, verification, training, evaluation, and
diagnosis) and links to the detailed guides below.

## Python environments

The two [uv](https://docs.astral.sh/uv/) environments keep Isaac Sim's dependencies
separate from training and verification. The [general environment](pyproject.toml)
uses NumPy 2.x from [uv.lock](uv.lock) and pins PyTorch 2.7.0. The
[simulator environment](requirements-sim.txt) pins NumPy 1.26.0 and the
CUDA 12.8 build of PyTorch 2.7.0 (`2.7.0+cu128`).

| | General environment | Simulator environment |
|---|---|---|
| Folder | `.venv` | `.venv-sim` (or the Isaac Lab container) |
| Created by | `make install-gen` | `make install-sim` |
| Activated by | `make launch-gen` (a new shell; `exit` leaves it), or `source .venv/bin/activate` | `make launch-sim` (a new shell; `exit` leaves it), or `source scripts/sim_env.sh` |
| Prompt starts with | `general` | `simulator` |
| Used for | `lerobot-train`, `lerobot-dataset-viz`, `scripts/store.py`, `hf`, `make test` | `scripts/datagen/generate.py`, `scripts/teleop.py`, `scripts/rollout.py`: everything that starts Isaac Sim |

`uv run` inside the simulator shell still uses the general environment, and
prints a harmless `VIRTUAL_ENV ... does not match` warning. Setup is described
in [Getting Started §3](docs/getting_started.md#3-step-0-set-up-the-machine).

## Pipeline

| Step | Runs in | Guide |
|---|---|---|
| 0. Set up the machine | General and simulator environment | [Getting Started §3](docs/getting_started.md#3-step-0-set-up-the-machine) |
| 1. Choose a task | – | [Getting Started §4](docs/getting_started.md#4-step-1-choose-a-task) |
| 2. Record demonstrations | Simulator environment | [Data Collection](docs/data_collection.md) |
| 3. Inspect and verify the dataset | General environment | [Dataset Visualizer](docs/lerobot_dataset_visualizer.md), [Data Verification](docs/data_verification.md) |
| 4. Train a policy | General environment | [LeRobot Training](docs/lerobot_training.md) |
| 5. Evaluate the policy | Simulator environment | [Rollout](docs/rollout.md) |
| 6. Diagnose and iterate | General environment | [Getting Started §9](docs/getting_started.md#9-step-6-diagnose-and-iterate) |

## Documentation

| Document | Content |
|---|---|
| [Getting Started](docs/getting_started.md) | End-to-end walkthrough, key terms, setup, repository layout |
| [Data Collection](docs/data_collection.md) | State machine, keyboard teleoperation, adjustable settings, recorder |
| [LeRobot Dataset Visualizer](docs/lerobot_dataset_visualizer.md) | Inspecting recorded episodes |
| [Data Verification](docs/data_verification.md) | The verification store and the three generalization axes: writing specs, verifying, comparing rollouts, querying with SPARQL |
| [Object Poses: Object Position](docs/object_pose.md) | Axis Object Poses: where the objects start |
| [Image Augmentations: Lighting](docs/image_augmentation.md) | Axis Image Augmentations: light intensity and color temperature |
| [Object Properties: Referencing Objects by Color](docs/object_property.md) | Axis Object Properties: how the task text names the objects |
| [LeRobot Training](docs/lerobot_training.md) | Training flags, multi-GPU, checkpoint layout |
| [Rollout](docs/rollout.md) | Rollout flags, eval files, policy input and output contract |
| [Adding a New Task](docs/adding_new_task.md) | Writing and registering a self-defined task |

## License

The physical-ai26-course-project team's original contributions are licensed under
the [MIT + NO CLAUDE License (MITNC-1.0)](LICENSE). Section 2 defines the
excluded parties and uses. Commercial use by other licensees is permitted
subject to the license terms.

The [HCIS-Lab course framework](https://github.com/WildPig2077/physical-ai26-course-project/tree/99327bfdbab576536b0250055b45ba6d5448d718)
retains its [MIT license](LICENSE-HCIS-Lab). In files derived from that
framework, MITNC-1.0 applies only to the team's original additions. Third-party
assets and dependencies retain their respective licenses.
