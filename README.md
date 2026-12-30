# Physical AI · Robot Learning from Evaluation Feedback

**[英文期末報告（兩階段，15 頁）](docs/report/report.pdf)** · [重建報告與實驗數據](docs/report/README.md) · [組內模型與示範](docs/project-resources.md)

> **[Advanced 固定方向保留集](docs/advanced-level/house-heldout-v4.md)**　凍結 55 筆示範的模型，改變綠橋與紅頂的初始 XY，30 題全數通過，中位完成時間 12.30 秒。[逐題數據](docs/advanced-level/evidence/heldout-v4-episodes.csv) · [中斷批次差異](docs/advanced-level/evidence/heldout-v4-overlap.json)

> **[專案交接](HANDOFF.md)**　[歷史修正版](docs/advanced-level/house-side-recovery.md)的 96 題側倒開發實測中，有 **89 題**撤手後持續承重，**85 題**也通過原線速判定。<br>
> **[12/30 實測 · PR #80](https://github.com/WildPig2077/physical-ai26-course-project/pull/80)**　原 55 筆模型重跑[四批側倒開發題](docs/advanced-level/house-grasp-review.md)，A → B → G2 → G4 持續承重 **90 → 92 → 95 → 96／96**，含線速的原判定 **86 → 87 → 90 → 90／96**。[第 58 題的相機與接觸曲線](docs/advanced-level/house-grasp-review.md#第-58-題的定向對照)顯示指墊平移能翻正。[48 題新擺位](docs/advanced-level/house-side-transfer.md)的 A、G4 同為 **40/48**，失敗的 8 題相同。<br>
> [七筆示範重建](docs/advanced-level/house-local-rebuild.md) · [七筆模型的側倒複測](docs/advanced-level/house-seven-recheck.md) · [組內資料與權重](docs/project-resources.md) · [下一步與待確認事項](HANDOFF.md#接續工作) · [逐階段紀錄](HANDOFF.md#實驗紀錄) · [免模擬驗算](HANDOFF.md#從哪裡開始重現) · [全部更新](https://github.com/WildPig2077/physical-ai26-course-project/commits/main/HANDOFF.md)

| 階段與研究問題 | 從這裡開始 |
|---|---|
| **[Entry Level · 三顆積木入盒](#entry-level)**<br>積木換了位置，機械手臂還能把三顆都放進盒子嗎？ | [雙相機實測](#entry-level) · [視覺對照](#視覺對照) · [54 回合互動表](#收納盒位置實驗) |
| **[Advanced Level · 紅頂小房子](docs/advanced-level/README.md)**<br>固定方向下，v4 在兩台機器各完成 20/20 個開發擺位。兩件同時改位置和朝向，[前視原版完成 47/48 個開發擺位](docs/advanced-level/house-xy-yaw-d-seeds.md)。 | [四張相機畫面](#advanced-level) · [堆疊實測](docs/advanced-level/house-assembly-baseline.md) · [方向實測](docs/advanced-level/house-xy-yaw-rollouts.md) · [倒放、扶正再堆疊](docs/advanced-level/house-righting.md) · [資料驗證](docs/advanced-level/README.md#資料驗證) · [重現清單](docs/advanced-level/README.md#重現清單) |

[文件總覽](docs/README.md) · [資料與模型下載](docs/project-resources.md) · [安裝環境](docs/getting_started.md) · [課程框架](#course-framework) · [協作規則](AGENTS.md)

## Entry Level

我們用 10 筆示範訓練 **BlockIL**，讓 Franka Panda 依前視 RGB 影像調整抓取動作。凍結模型後，公開場景的 **50 組新擺位全部完成**。但當盒子移動 6 公分，夾爪開啟的位置幾乎沒變。

[Entry 英文報告 PDF](docs/entry-level/report.pdf)　·　[示範與訓練](#示範與訓練)　·　[重現程式](scripts/blockil/README.md)　·　[工程索引](docs/entry-level/README.md)

![實際自主抓取回合，左側前視相機，右側腕部相機。依序搬運藍色圓柱、綠色橋形積木、紅色三角柱。](docs/entry-level/blockil/rollout.webp)

**左｜前視，模型輸入**　　**右｜腕部，觀察用**　　Isaac Sim 5.1.0 · 約 2.67 倍速 · 展示回合 seed 9182

![公開場景 50 回合全數成功，每回合 1522 步，中位數 25.37 模擬秒。訓練資料為 10 筆示範。](docs/entry-level/blockil/public.svg)

<details>
<summary><b>50/50 如何計算？</b>　查看兩批種子、成功條件與限制</summary>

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

**盒子平移 60 mm，夾爪開爪位置只改變了 0.23 mm。** 這是 24 回合、72 次開爪相對配對原位的水平位移中位數。實驗支持模型能容忍這些偏移，還不能證明它會追蹤盒子。

我們重用第一批的前六組積木排列，各測九個盒子起點。**點下方任一數字**，查看該回合最後一幀的前視與腕部影像。欄位是位移方向與公分數，數字是最後半秒中三顆積木相對末步的最大位移（mm）。⚠ 標出兩次未達穩定門檻的回合。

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

### 重現與協作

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

## Advanced Level

**紅頂側倒時，機械手臂能先把它扶正，再蓋好小房子嗎？** [原創任務](docs/advanced-level/README.md)用示範學習抓放動作，根據影像估計兩件積木的位置和角度。直立抓放與側倒扶正分開驗證，以下均為開發實驗。

<details open>
<summary><b>從端面著地到屋頂就位</b>　展開或收合四張模擬相機畫面</summary>

| ① 起步時紅頂側倒 | ② 從腕部看指尖推動 | ③ 撤手後重新定位 | ④ 堆疊後開爪撤離 |
|---|---|---|---|
| ![紅頂以三角形端面貼桌](docs/advanced-level/evidence/e-side.png) | ![指尖接觸並推動紅頂](docs/advanced-level/evidence/e-turn.png) | ![紅頂以底面站穩](docs/advanced-level/evidence/e-upright.png) | ![紅頂落在綠橋上，手臂已撤離](docs/advanced-level/evidence/e-stack.png) |

這四張畫面來自同一次校準，未計入[側倒扶正的 240 次執行](docs/advanced-level/house-righting.md)。判分還要核對承重、速度、對齊和持續時間。

**側倒後的完整任務**　[四批開發擺位與逐題證據](docs/advanced-level/house-side-recovery.md)共 96 題。原版到修正版，撤手後能持續承重的由 **79 題增至 89 題**，同時通過原線速判定的由 **75 題增至 85 題**。兩版使用相同的 v4 權重。

</details>

<details>
<summary><b>兩件都轉向</b>　48 個開發擺位完成 47 題，為何還要另測 21 題？</summary>

![示範的紅頂都在橋右側，雙旋轉開發組涵蓋左右兩側，仍有 21 格未測](docs/advanced-level/evidence/d-coverage.png)

[原本 48 個家族](docs/advanced-level/house-xy-yaw-d-seeds.md)平均分布在六種轉角範圍內，配合相對位置後卻只出現 27 種組合。每個空格取第一個符合條件的新家族，[原前視策略另完成 20/21 題](docs/advanced-level/house-xy-yaw-gaps.md)。唯一逾時題已有支撐，但紅頂線速每隔一步就超標。

</details>

[判分與重現](docs/advanced-level/house-assembly-protocol.md) · [示範如何轉成動作](docs/advanced-level/house-visual-il.md) · [接觸、追蹤與 RL 的研究依據](docs/advanced-level/house-manipulation-literature.md)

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
