# Physical AI｜換個位置，機械手臂還能放對嗎？

**[下載英文報告影片（MP4，2 分 47 秒）](https://github.com/WildPig2077/physical-ai26-course-project/releases/download/showcase-20261230/video-gpt-realtime-2.1-captioned.mp4)**　·　英文 AI 旁白與內嵌英文字幕　·　27.3 MB

<details>
<summary>展開影片封面與章節</summary>

[![From pickup to assembly 影片封面，點圖下載英文字幕版](docs/showcase/media/report-video.jpg)](https://github.com/WildPig2077/physical-ai26-course-project/releases/download/showcase-20261230/video-gpt-realtime-2.1-captioned.mp4)

- **00:00**　三顆積木入盒。移除影像位置資訊，手臂還能抓準嗎？
- **00:55**　移動收納盒，觀察夾爪的放手點有沒有跟著移動。
- **01:07**　把紅色屋頂放上窄橋，檢查鬆爪後能否穩定支撐。
- **01:46**　側倒扶正。兩個平台都通過 90/96，逐題比對卻有 6 題結果不同。

</details>

**[英文期末報告 · 15 頁 PDF（兩階段整合）](docs/report/report.pdf)**　·　**[下載互動成果瀏覽器（HTML）](https://github.com/WildPig2077/physical-ai26-course-project/releases/download/showcase-20261230/explore.html)**　·　[模型與資料集](docs/project-resources.md)　·　[線上比較 24 組倒向](docs/showcase/directions.md)　·　[重現與協作](#重現與協作)　·　[交接紀錄](HANDOFF.md)

我們在 Isaac Sim 5.1.0 讓 Franka Panda 執行兩階段操作：**Entry Level** 將三顆積木收入固定收納盒；**Advanced Level** 則將放置目的地改為會隨每回合移動的窄橋頂面，並進一步擴展至雙物件旋轉與紅頂側倒扶正。**我們分別移動積木與放置目標，檢查手臂會不會跟著改變抓取點和放手點。**

| [Entry Level｜把三顆積木收入盒子](#entry-level) | [Advanced Level｜把紅頂放穩在窄橋上](#advanced-level) |
|:---|:---|
| [![前視相機實測，依序收好藍色圓柱、綠橋和紅色三角柱](docs/showcase/media/entry.webp)](#entry-level) | [![直立的紅頂從桌上被夾起、對準綠橋，開爪後仍穩定](docs/showcase/media/advanced.webp)](#advanced-level) |
| **[50 / 50](docs/entry-level/blockil/public50.csv)**　課程公開場景（積木起點隨機）<br>三顆積木的根節點首次同時進入盒內判定框，完成時間中位數 **25.37 秒**。 | **[30 / 30](docs/advanced-level/evidence/heldout-v4-episodes.csv)**　凍結直立保留集（含未訓練左側與越界區）<br>撤手後穩定持續 0.5 秒且無碰牆，完成時間中位數 **12.30 秒**。<br>**47 / 48** 雙物件旋轉　·　**96 / 96** 側倒開發承重（**90 / 96** 含線速）　·　**40 / 48** 側倒新擺位 |

> **影像與互動檢視**：左動畫為獨立展示回合（3 倍速），右動畫為直立保留集第 0 回合（1.4 倍速），詳見[影像來源](docs/showcase/media/SOURCE.md)。需暫停影格或切換不同判定口徑時，請下載 [explore.html（6.7 MB）](https://github.com/WildPig2077/physical-ai26-course-project/releases/download/showcase-20261230/explore.html) 於本機瀏覽器開啟（[使用說明](docs/showcase/README.md) · [版本附件](https://github.com/WildPig2077/physical-ai26-course-project/releases/tag/showcase-20261230)）。

---

## 核心發現：換掉條件後，手臂真的看懂了嗎？

下表彙整兩階段四組關鍵對照實測（各列任務、條件與分母各自獨立，不合併計分）：

| 階段與控制變因 | 實測結果 | 直接結論 |
|:---|:---|:---|
| **Entry** · [移除積木位置影像特徵](#視覺對照) | **12/12 → 3/12** | 同模型、同起點，視覺位置特徵讓抓取多完成 9 題。 |
| **Entry** · [將收納盒平移 60 mm](#收納盒位置實驗) | 開爪位置只移動 **0.229 mm** | 四向 60 mm 組 24/24 入盒。模型沒有盒位輸入，入盒成功無法證明手臂會追蹤盒子。 |
| **Advanced** · [將綠橋平移 55 mm（平滑軌跡版）](#綠橋追蹤實測移橋-55-mm) | 開爪跟隨移動 **54.28 mm（4/4）**<br>鎖定綠橋特徵即 **0/4（−0.0003 mm）** | 這四例顯示手臂會依起步影像改變放手點。這裡使用平滑軌跡版，直立保留集則使用抓高 5 mm 版。 |
| **Advanced** · [讓紅頂初始側倒並移至全新擺位](#側倒的屋頂) | 開發 96 題承重 **90 → 96/96**（含線速 **86 → 90/96**）<br>全新 48 題含線速 **40/48** | 開發集 96 題全數放妥承重（6 題僅末段線速微超 15 mm/s）；全新 48 題中，2 題規劃拒絕、4 題等不到起推條件、1 題推後未扶正。已扶正的 41 題中有 **40/41** 成功堆疊。 |

### 哪些動作從示範學到？哪些由視覺與幾何控制完成？

本專題採用**模仿學習結合視覺與幾何控制**，未使用強化學習，且所有結果均為 Isaac Sim 5.1.0 模擬實測（未上真機）。

| 任務與策略 | 從示範資料學到 | 由程式設定或視覺幾何計算 |
|:---|:---|:---|
| **Entry 積木入盒** · [BlockIL v1](scripts/blockil/policy.py) | 以 10 筆自製教師示範學習「積木畫面中心 → 各步關節軌跡調整量」。 | 前視 RGB 顏色與亮度估計積木中心；抓取順序與開合時序固定，未使用盒子位置。 |
| **Advanced 直立堆疊** · [VisualIL v4](scripts/advanced/house_visual_il.py) | 以 55 筆右側示範學習「紅頂＋綠橋影像中心與起步 J3 → 775 步抓放軌跡」。 | 起步前視影像同時定位兩物件；開迴路依預測軌跡抓放。 |
| **Advanced 雙旋轉與側倒扶正** · [控制管線](scripts/diagnostics/house_righting/rollout.py) | 沿用 `VisualIL v4` 學得的基準抓放軌跡、位移增益與開合節奏。 | 雙旋轉用[前視幾何](scripts/diagnostics/house_yaw_commands.py)估計起始偏航並規劃腕部轉角。側倒才加入淨空檢查、側推扶正及第 440 步二次觀測，確認直立後才接續抓放。 |

---

## Entry Level

**課程任務｜三顆積木入盒（Toy Blocks Collection）**　在課程 §2.1 公開設定下，**BlockIL v1**（10 筆自製教師示範）於兩批共 50 個不重複公開擺位達成 **50/50**。評測使用本組[自訂 NPZ 載入器](scripts/blockil/run_public.py)，完整沿用課程的[任務場景與官方入盒判定](eval/toy_blocks_collection_eval.py)。

[最終整合報告 15 頁 PDF](docs/report/report.pdf) · [Entry 階段報告存檔（10 頁 PDF）](docs/entry-level/report.pdf) · [重現程式](scripts/blockil/README.md) · [Entry 工程索引](docs/entry-level/README.md)

<details>
<summary><b>觀看雙相機自主抓取完整回合</b>（左：模型輸入前視畫面；右：觀察用腕部相機）</summary>

![實際自主抓取回合，左側前視相機，右側腕部相機。依序搬運藍色圓柱、綠色橋形積木、紅色三角柱。](docs/entry-level/blockil/rollout.webp)

**左｜前視相機（模型輸入）**　　**右｜腕部相機（僅供觀察）**　　Isaac Sim 5.1.0 · 約 2.67 倍速 · 展示回合 `seed 9182`

</details>

<details>
<summary><b>展開 50/50 公開評測明細</b>（兩批 25 環境獨立種子、官方判定口徑與信賴區間）</summary>

![公開場景 50 回合全數成功，每回合 1522 步，中位數 25.37 模擬秒。訓練資料為 10 筆示範。](docs/entry-level/blockil/public.svg)

[官方公開評測](eval/toy_blocks_collection_eval.py)在 60 秒內第一次偵測到三顆積木的根節點同時進入盒內指定範圍即判定成功並結束回合（該瞬時最後一顆可能尚未完全靜止）。

| 固定模型配置 | 不重複擺位 | 完成 | 逾時 | 完成時間中位數 |
|:---|---:|---:|---:|---:|
| BlockIL v1（`seed 271828`） | 25 | 25 | 0 | 25.37 秒 |
| BlockIL v1（`seed 314159`） | 25 | 25 | 0 | 25.37 秒 |

兩批各以 25 平行環境獨立執行，均於第 1,522 步完成（60 Hz），排除開發對照、展示與移盒實驗。在獨立同分布假設下 Wilson 95% 信賴區間為 92.9%–100%。[50 回合逐筆明細](docs/entry-level/blockil/public50.csv) · [單回合六個關鍵時刻](docs/entry-level/blockil/sequence.jpg)

</details>

### 視覺對照

**積木換了位置後，視覺特徵對抓取有多大貢獻？** 我們將凍結的 **BlockIL v1** 放在同一批 12 組開發擺位（`seed 443`，固定光照、模型權重與開合時機）各跑兩次：正常讀取積木影像中心時完成 **12/12（100%）**；僅將位置特徵歸零（使其輸出單一固定軌跡）時降至 **3/12（25%）**。另並列 24 筆示範重訓的 **BlockIL v2**（同樣 **12/12**）供參照。

![每欄是同一組擺位。比較第一列和第三列，v1 使用積木位置資訊時全部成功，不使用時只有 01、09、11 成功。第二列是增加示範後的 v2。](docs/entry-level/blockil/vision.svg)

<details>
<summary><b>展開第 00 組擺位的消融對照與三段視覺更新時序</b></summary>

**使用積木位置資訊（1,522 步成功，25.37 秒）**：藍、綠、紅依序入盒。

![v1 在開發場景 00 的六個時刻](docs/entry-level/blockil/with-xy.jpg)

**位置特徵歸零（60 秒逾時）**：三次閉爪時間相同，僅紅色三角柱落入盒內。

![同一擺位下，固定的抓取軌跡只讓紅色積木入盒](docs/entry-level/blockil/without-xy.jpg)

| 抓取目標 | 前視 RGB 取樣列（0 起算） | 首次張爪命令步（1 起算） |
|:---|:---|---:|
| 藍色圓柱 | 22、26、30、34 | 469 |
| 綠色橋形積木 | 526、536、546、556 | 993 |
| 紅色三角柱 | 1048、1058、1068、1078 | 1517 |

每次抓取前取四幀畫面中心中位數，由嶺回歸輸出七軸關節角度與夾爪指令；兩次視覺更新間為開迴路執行。[12 組配對明細](docs/entry-level/blockil/paired12.csv) · [模型程式](scripts/blockil/policy.py)

</details>

### 收納盒位置實驗

**盒子平移 60 mm 時，夾爪開爪位置僅改變 0.229 mm**（24 回合、72 次開爪相對原位的水平位移中位數）。這說明 Entry 成績來自寬大收納盒的幾何容錯，而非視覺追蹤盒位——也正是我們設計 Advanced 窄橋堆疊任務的核心動機。

我們取公開場景前 6 組積木擺位，各自測試 9 種盒子起點（共 54 回合，獨立於上方 50 回合統計）。**54/54 皆達官方入盒判定，其中 52/54 通過末段半秒穩定與開爪檢查。** 點下方任一數字可查看該回合末幀雙相機畫面（數字為最後 0.5 秒三顆積木最大位移 mm；⚠ 標示兩次超過 2 mm 穩定門檻的回合）：

| 擺位（原檔標記） | 原位 | X−3 cm | X+3 cm | Y−3 cm | Y+3 cm | X−6 cm | X+6 cm | Y−6 cm | Y+6 cm |
|:--|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 第 1 組（A） | **[6.43](docs/entry-level/blockil/views/A-center.jpg)** ⚠ | [0.15](docs/entry-level/blockil/views/A-x-minus3.jpg) | **[9.95](docs/entry-level/blockil/views/A-x-plus3.jpg)** ⚠ | [0.37](docs/entry-level/blockil/views/A-y-minus3.jpg) | [0.12](docs/entry-level/blockil/views/A-y-plus3.jpg) | [1.56](docs/entry-level/blockil/views/A-x-minus6.jpg) | [0.09](docs/entry-level/blockil/views/A-x-plus6.jpg) | [0.56](docs/entry-level/blockil/views/A-y-minus6.jpg) | [0.22](docs/entry-level/blockil/views/A-y-plus6.jpg) |
| 第 2 組（B） | [0.38](docs/entry-level/blockil/views/B-center.jpg) | [0.20](docs/entry-level/blockil/views/B-x-minus3.jpg) | [0.18](docs/entry-level/blockil/views/B-x-plus3.jpg) | [0.15](docs/entry-level/blockil/views/B-y-minus3.jpg) | [0.01](docs/entry-level/blockil/views/B-y-plus3.jpg) | [0.01](docs/entry-level/blockil/views/B-x-minus6.jpg) | [0.03](docs/entry-level/blockil/views/B-x-plus6.jpg) | [0.46](docs/entry-level/blockil/views/B-y-minus6.jpg) | [＜0.01](docs/entry-level/blockil/views/B-y-plus6.jpg) |
| 第 3 組（C） | [0.19](docs/entry-level/blockil/views/C-center.jpg) | [0.13](docs/entry-level/blockil/views/C-x-minus3.jpg) | [0.06](docs/entry-level/blockil/views/C-x-plus3.jpg) | [0.38](docs/entry-level/blockil/views/C-y-minus3.jpg) | [0.17](docs/entry-level/blockil/views/C-y-plus3.jpg) | [0.16](docs/entry-level/blockil/views/C-x-minus6.jpg) | [0.36](docs/entry-level/blockil/views/C-x-plus6.jpg) | [0.31](docs/entry-level/blockil/views/C-y-minus6.jpg) | [0.48](docs/entry-level/blockil/views/C-y-plus6.jpg) |
| 第 4 組（D） | [0.14](docs/entry-level/blockil/views/D-center.jpg) | [0.11](docs/entry-level/blockil/views/D-x-minus3.jpg) | [0.20](docs/entry-level/blockil/views/D-x-plus3.jpg) | [0.13](docs/entry-level/blockil/views/D-y-minus3.jpg) | [0.01](docs/entry-level/blockil/views/D-y-plus3.jpg) | [1.80](docs/entry-level/blockil/views/D-x-minus6.jpg) | [0.21](docs/entry-level/blockil/views/D-x-plus6.jpg) | [0.08](docs/entry-level/blockil/views/D-y-minus6.jpg) | [0.14](docs/entry-level/blockil/views/D-y-plus6.jpg) |
| 第 5 組（E） | [0.02](docs/entry-level/blockil/views/E-center.jpg) | [0.06](docs/entry-level/blockil/views/E-x-minus3.jpg) | [0.04](docs/entry-level/blockil/views/E-x-plus3.jpg) | [0.02](docs/entry-level/blockil/views/E-y-minus3.jpg) | [1.11](docs/entry-level/blockil/views/E-y-plus3.jpg) | [0.29](docs/entry-level/blockil/views/E-x-minus6.jpg) | [0.19](docs/entry-level/blockil/views/E-x-plus6.jpg) | [0.13](docs/entry-level/blockil/views/E-y-minus6.jpg) | [1.85](docs/entry-level/blockil/views/E-y-plus6.jpg) |
| 第 6 組（F） | [0.01](docs/entry-level/blockil/views/F-center.jpg) | [0.19](docs/entry-level/blockil/views/F-x-minus3.jpg) | [0.27](docs/entry-level/blockil/views/F-x-plus3.jpg) | [0.71](docs/entry-level/blockil/views/F-y-minus3.jpg) | [0.18](docs/entry-level/blockil/views/F-y-plus3.jpg) | [0.09](docs/entry-level/blockil/views/F-x-minus6.jpg) | [0.17](docs/entry-level/blockil/views/F-x-plus6.jpg) | [0.04](docs/entry-level/blockil/views/F-y-minus6.jpg) | [0.33](docs/entry-level/blockil/views/F-y-plus6.jpg) |

<details>
<summary><b>展開穩定性細節：為何 54 次全入盒，有 2 次未過末段穩定檢查？</b></summary>

關閉官方達標即停機制並延跑至第 1,615 步，本組另要求最後 30 步維持開爪、雙指各張開 ≥ 39 mm 且三顆積木三維位移皆 < 2 mm。兩次未過皆發生在第 1 組的紅色三角柱（原位 6.43 mm、X+3 cm 9.95 mm），說明單看入盒瞬間會漏掉放手後滑動。

![排列 A 的紅色三角柱在最後 30 步的位移。原位最大 6.43 mm，X 正向 3 cm 最大 9.95 mm，X 正向 6 cm 最大 0.06 mm。](docs/entry-level/blockil/settling.svg)

| 盒子偏移 | 官方入盒判定 | 末段開爪且穩定 | 開爪位置偏移中位數 |
|:---|---:|---:|---:|
| 原位（0 cm） | 6 / 6 | 5 / 6 | 基準 |
| 四向 3 cm | 24 / 24 | 23 / 24 | 0.256 mm |
| 四向 6 cm | 24 / 24 | 24 / 24 | 0.229 mm |

[54 回合逐筆讀值](docs/entry-level/blockil/box54.csv) · [紅色三角柱逐步位移](docs/entry-level/blockil/red-prism.csv)

</details>

### 示範與訓練

<details>
<summary><b>展開 Entry 資料覆蓋（10 → 24 筆）與 ACT vs. BlockIL 訓練曲線</b></summary>

共保留 37 筆不重複示範（鍵盤遙操作 11 筆、自製教師 26 筆、官方狀態機 0 筆）。`BlockIL v1` 使用 10 筆教師示範，`BlockIL v2` 擴充至 24 筆補齊 4 cm 粗網格（9/12 → 12/12）；在 2 cm 細網格（每格 ≥ 5 筆）下僅 1/27 格達標。

![綠、藍、紅三顆積木的起點格數，粗網格從 9/12 提升至 12/12。](docs/entry-level/blockil/coverage.svg)

對照兩組 2,000 步 **ACT**（鍵盤 10 筆、教師 10 筆），在 `seed 42` 兩題共同開發擺位均逾時（0/2），同條件下 **BlockIL v1** 完成 2/2；擴充至 24 筆示範後，兩筆保留示範的七軸離線 MAE 由 `0.108°` 降至 `0.040°`，但配對 12 題兩版皆 12/12，最終公開評測固定採用 `BlockIL v1`。

[另外 8 組新擺位的配對實測](docs/entry-level/paired-audit/README.md)中，10 筆到 24 筆的粗網格涵蓋從 5/8 提升到 8/8。兩版都完成 8/8，每題均為 25.37 秒。這批測試沒有顯示成功率或時間改善，也不併入上方 50 題。

![ACT 兩組訓練的每批損失與 100 次更新移動平均](docs/entry-level/blockil/act-loss.png)
![三種積木的訓練誤差與交叉驗證選參](docs/entry-level/blockil/v1-loss.png)

[分格計數](docs/entry-level/blockil/coverage.csv) · [粗網格規格](scripts/blockil/teacher.ttl) · [細網格規格](scripts/blockil/public.ttl)

</details>

---

## Advanced Level

**自訂任務｜紅頂小房子（House Assembly）**　依課程 §2.2 要求，我們沿用 Entry 資產（平頂綠橋 `64.26 × 38.55 mm` 與紅三角屋頂底面 `70.71 × 35.39 mm`）設計窄面精密堆疊任務，並補齊**自訂持續成功判定**、**本體論驗證擴充（`RelativePoseAxis`）**、**視覺追蹤策略**與**多階段泛化評測**。

- **五重持續成功條件（60 Hz、20 秒上限）**：以 USD 幾何中心計算，須連續 30 個物理步（0.5 秒）同時滿足：① 平面置中（橋跨 ≤ 15 mm、橋厚 ≤ 12 mm）、② 落座（中心高差 30.955–44.955 mm，名義 36.955 mm。屋頂底面中心離橋面至多 1 mm，底面任一角低於橋頂延伸平面不得超過 1 mm）、③ 姿態直立且軸向對齊（傾角 ≤ 10°、長軸夾角 ≤ 15° 含 180° 對稱）、④ 完全撤爪（指距合計 ≥ 65 mm、TCP 高於屋頂 ≥ 40 mm）、⑤ 兩物線速皆 < 15 mm/s。另以接觸感測器獨立確認「屋頂由綠橋支撐、綠橋由桌面支撐、機械臂未接觸兩物」。[協定與判分](docs/advanced-level/house-assembly-protocol.md) · [判分程式](packages/simulator/src/simulator/tasks/house_assembly/success.py)

### 擴充本體論資料驗證：`RelativePoseAxis`

對於雙物件堆疊任務，單看各物件絕對位置（`ObjectPoseAxis`）無法分辨兩者的相對左右配置。我們在 `packages/data_verification` 新增第四條驗證軸 **[RelativePoseAxis](packages/data_verification/src/data_verification/axes/relative_pose/)**（含專屬 SHACL 形狀、SPARQL 缺口查詢與覆蓋熱圖，通過 135 項驗證回歸測試）。

| 綠橋絕對位置（4/8 格達標，門檻 ≥ 4） | 紅屋頂絕對位置（4/8 格達標，門檻 ≥ 4） | 新增：紅相對綠位移 ΔX、ΔY（4/8 格達標，門檻 ≥ 6） |
|:---:|:---:|:---:|
| ![綠橋絕對位置熱圖](docs/report/assets/green.png) | ![紅屋頂絕對位置熱圖](docs/report/assets/red.png) | ![紅相對綠位移熱圖](docs/report/assets/relative.png) |

上圖為第一輪 55 筆右側示範（`house_assembly_iter1`，42,625 幀）的雙軸驗證結果：所有示範的紅屋頂皆位於綠橋 `+X` 右側，四個左側相對位置格全為 0。我們另從這 55 筆構造兩組各 44 筆的受控子集，在兩張單物件絕對位置熱圖完全相同的前提下，`RelativePoseAxis` 成功辨識出隱藏的相對位置缺口（3/8 → 4/8 格達標），顯示單物件網格看不到這個缺口。[兩組重新訓練](docs/advanced-level/house-coverage-refit.md)後，五個未參與兩組擬合的起點上，閉爪與放手平均位置誤差分別由 0.974、0.606 mm 變為 0.989、0.615 mm。這批離線樣本沒有顯示穩定的預測改善。[55 筆覆蓋驗證報告](docs/advanced-level/house-coverage.md) · [本組位置規格](docs/advanced-level/specs/object_pose.ttl) · [相對位置規格](docs/advanced-level/specs/relative_pose.ttl)

### 直立保留集 30/30 與綠橋追蹤實測

#### 凍結保留集一次評測（30 / 30 全數通過）

雖然 55 筆訓練示範中紅屋頂全位於綠橋右側，我們先凍結 **VisualIL v4**（`db42e1aff668`），再於事前凍結且無近重複洩漏（與訓練資料最近 XY 距離 `22.32 mm > 10 mm`）的 **30 題保留集**一次評測，包含未訓練的左側、對角與越界區域：

| 保留集分區（固定朝向，30 題） | 題數 | 五重原判定通過 | 末 30 步持續承重 | 雙軸覆蓋狀態（實測起步） |
|:---|---:|---:|---:|:---|
| 右側（訓練側） | 9 | **9 / 9** | 9 / 9 | 兩軸皆覆蓋 9 題 |
| 左側（未訓練側） | 9 | **9 / 9** | 9 / 9 | 未覆蓋 9 題 |
| 對角組合 | 6 | **6 / 6** | 6 / 6 | 兩軸皆覆蓋 2 題、未覆蓋 4 題 |
| 範圍外推（越界） | 6 | **6 / 6** | 6 / 6 | 未覆蓋 6 題 |
| **合計** | **30** | **30 / 30（100%）** | **30 / 30** | 覆蓋內 **11/11** · 覆蓋外 **19/19** |

30 題均無後牆接觸，完成時間中位數 **12.30 秒**、末段平面中心誤差中位數 **5.646 mm**。同資料在固定 20 題開發集上，**ACT（2,000 步）**為 `0/20`，**VisualIL v4** 本機與雲端皆 `20/20` 且將閉爪前指尖碰桌由 v3 的 `15/20` 降至 `0/20`。[保留集稽核報告](docs/advanced-level/house-heldout-v4.md) · [固定方向基準與接觸取捨](docs/advanced-level/house-assembly-baseline.md)

#### 綠橋追蹤實測（移橋 55 mm）

為直接回應 Entry 移盒實驗的疑問，我們從四個開發類別各取首例，固定紅屋頂與機械臂起步，只將綠橋沿 +X / −X / +Y / −Y 平移 **55 mm**（以平滑軌跡版 `VisualIL v2` 執行 12 回合對照，區別於直立保留集採用的抓高 5 mm 版）：

| 條件（4 組擺位 × 3 次獨立重設） | 模型接收的綠橋影像特徵 | 成功且持續承重 | 實測張爪 TCP 跟隨位移中位數 |
|:---|:---|---:|---:|
| 綠橋原位 | 當次起步前視圖 | **4 / 4** | 基準 |
| 綠橋平移 55 mm | 當次起步前視圖 | **4 / 4** | **+54.28 mm**（預測 +54.73 mm） |
| 綠橋平移 55 mm（特徵鎖定消融） | 強制替換為原位綠橋特徵 | **0 / 4** | **−0.0003 mm** |

這四組對照支持模型依起始影像調整放手落點。橋在回合中保持原位，尚未測試追蹤移動中的目標。[移橋追蹤詳情](docs/advanced-level/house-visual-bridge.md)

### 雙物件旋轉泛化（47/48 ＋ 缺口補測 20/21）

進一步對紅屋頂與綠橋同時加入獨立旋轉偏航：在 **48 個雙旋轉開發擺位**中，前視視覺策略完成 **47/48**（中位完成時間 `12.30 秒`；真值對照 `44/48`）。為檢查相對位置 × 目標轉角的 48 格覆蓋，我們針對原先空白的 21 格各補測一個新家族，獨立完成 **20/21**（左側 12/12、右側 8/9；唯一逾時題已承重置中，僅末段線速微超 15 mm/s）。

<details>
<summary><b>展開雙旋轉 48 格覆蓋缺口補測圖</b></summary>

![示範的紅頂都在橋右側，雙旋轉開發組涵蓋左右兩側，仍有 21 格未測](docs/advanced-level/evidence/d-coverage.png)

[雙旋轉 48 題明細](docs/advanced-level/house-xy-yaw-d-seeds.md) · [21 格缺口補測](docs/advanced-level/house-xy-yaw-gaps.md) · [腕部 J7 等價轉角設計](docs/advanced-level/house-yaw-fallback.md)

</details>

### 側倒的屋頂

最具挑戰性的情境讓紅屋頂一開始以三角端面側倒（±90° 滾轉）並搭配測試範圍內的位置與偏航，手臂必須先以指尖推動扶正、撤手後於第 440 步重新以視覺確認直立，再執行抓放堆疊：

| ① 紅頂初始側倒 | ② 指尖推動扶正 | ③ 第 440 步再觀察直立 | ④ 夾起放上綠橋並撤手 |
|:---:|:---:|:---:|:---:|
| ![前視，紅頂側倒](docs/advanced-level/evidence/e-side.png) | ![腕部視角，指尖推動紅頂](docs/advanced-level/evidence/e-turn.png) | ![前視，第 440 步檢查是否直立](docs/advanced-level/evidence/e-upright.png) | ![屋頂就位，夾爪撤離](docs/advanced-level/evidence/e-stack.png) |

*四階段示意取自[校準例 54](docs/advanced-level/house-righting.md)，僅供動作流程說明，未計入下方評測分母。*

下表在相同凍結 `VisualIL v4`（55 筆示範）下，比較**側倒基準版**（證據表標記 `A`）與整合「抓點重試＋二次觀測淨空守衛＋滑移追蹤與指墊平移」的**側倒改良整合版**（證據表標記 `G4`）：

| 評測集合（各列分母獨立） | 判定口徑 | 側倒基準版（A） | 側倒改良整合版（G4） | 變化與現象判讀 |
|:---|:---|---:|---:|:---|
| **開發集 96 題**（48 擺位 × 雙倒向） | 撤手持續承重 | 90 / 96 | **96 / 96** | **+6 題**（開發集全數穩穩放妥） |
| **開發集 96 題**（48 擺位 × 雙倒向） | 原判定（再加線速 < 15 mm/s） | 86 / 96 | **90 / 96** | **+4 題**（新增 7 題通過；另 3 題仍穩穩承重，僅末段線速略超 15 mm/s） |
| **[全新轉移集 48 題](docs/advanced-level/house-side-transfer.md)**（24 擺位 × 雙倒向） | 原判定（含線速） | 40 / 48 | **40 / 48** | **0 題**（41 題成功扶正並完成 **40/41** 堆疊；8 題失敗中有 **2 題規劃拒絕、4 題未達起推條件**） |

> **為何全新 48 題改良版與基準版同為 40/48？** 兩版的 8 題失敗中，**2 題規劃時預估對橋淨空不足 5 mm，另 4 題在起推前未能將手掌局部軸誤差降至 2 mm 以內**。這 6 題都沒開始推。兩版在全部 8 題失敗案例的完整命令都相同，48 題中沒有啟用指墊平移。後續可先檢查接近姿態與路徑，這批結果未驗證放寬淨空門檻的安全性。

<details>
<summary><b>同一起點只換倒向，結果會不同嗎？</b>（點開比較 ±90° 雙向實測）</summary>

固定紅頂與綠橋的平面位置與朝向，只換紅頂另一側三角端面著地（以新擺位 `9324-68` vs `9324-69` 為例）。觀察第二排最右一格（第 440 步再觀察）：左側推後仍側倒而停止抓放，右側已扶正直立並完成堆疊。

<table>
<tr><th width="50%">反側倒向（9324-68，−90°）· 推後仍側倒</th><th width="50%">正側倒向（9324-69，+90°）· 扶正並完成堆疊</th></tr>
<tr>
<td valign="top"><a href="docs/showcase/media/strips/9324-68.webp"><img src="docs/showcase/media/strips/9324-68.webp" alt="9324-68，六張前視影像"></a></td>
<td valign="top"><a href="docs/showcase/media/strips/9324-69.webp"><img src="docs/showcase/media/strips/9324-69.webp" alt="9324-69，八張前視影像"></a></td>
</tr>
</table>

在全新 24 組擺位中，改良整合版有 [17 組雙向皆通過](docs/showcase/directions.md#兩邊都通過)、[6 組單向通過](docs/showcase/directions.md#只有一邊通過)、[1 組雙向皆未起推](docs/showcase/directions.md#兩邊都沒能起推)。[線上查看全部 24 組雙向比較](docs/showcase/directions.md) · [物理判定明細](docs/advanced-level/evidence/transfer55-a-g4-9324-9325.csv)

</details>

<details>
<summary><b>查看全新 48 題中的 8 題失敗分類與 2 題碰橋紀錄</b></summary>

| 失敗階段 | 擺位案例（點選查看起步前視畫面） | 實測判讀 |
|:---|:---|:---|
| 起推前規劃拒收（2 題） | [9324-67](docs/showcase/media/transfer/9324-67-step0000.jpg)、[9325-56](docs/showcase/media/transfer/9325-56-step0000.jpg) | 預估工具或翻轉掃掠對橋淨空低於 5 mm，主動未起推。 |
| 接近逾時（4 題） | [9324-72](docs/showcase/media/transfer/9324-72-step0000.jpg)、[9324-73](docs/showcase/media/transfer/9324-73-step0000.jpg)、[9325-60](docs/showcase/media/transfer/9325-60-step0000.jpg)、[9325-66](docs/showcase/media/transfer/9325-66-step0000.jpg) | 起推前手掌局部軸誤差超過 2 mm，未在時限內達標。 |
| 推後未翻正（1 題） | [9324-68](docs/showcase/media/transfer/9324-68-step0000.jpg) | [第 440 步](docs/showcase/media/transfer/9324-68-step0440.jpg)仍維持側倒（約 90°）。 |
| 放置偏離橋心（1 題） | [9324-56](docs/showcase/media/transfer/9324-56-step0000.jpg) | [第 1,200 步](docs/showcase/media/transfer/9324-56-step1200.jpg)已放妥承重，但沿橋跨偏移 16.32 mm（門檻 15 mm）。 |

| 9324-56 起步（紅頂側倒） | 9324-56 末段（已承重但略偏 16.32 mm） |
|:---:|:---:|
| ![起步紅頂倒臥](docs/showcase/media/transfer/9324-56-step0000.jpg) | ![第 1200 步屋頂在橋上但沒有居中](docs/showcase/media/transfer/9324-56-step1200.jpg) |

另有 2 題雖通過任務判定但過程中短暫碰橋：[9324-65](docs/showcase/media/transfer/9324-65-step0662.jpg)（右指峰值 `0.587 N`）、[9325-68](docs/showcase/media/transfer/9325-68-step0662.jpg)（左指峰值 `0.710 N`），接觸力數值均完整保留於[診斷紀錄](docs/advanced-level/evidence/transfer55-diagnostics.csv)。[14 張關鍵診斷圖索引](docs/showcase/media/transfer/SOURCE.md) · [全部 48 題 371 張前視圖](docs/showcase/media/strips/SOURCE.md)

</details>

<details>
<summary><b>展開四版控制演進、7 筆重建模型複測與歷史基準對照</b></summary>

為便於對應原始 CSV 證據檔案，下表列出四個遞進控制版本在相同 96 題開發集上的含線速原判定通過數：
- **側倒基準版（代號 A）**：基礎扶正與抓放對照版。
- **擴大抓點＋額外降爪版（代號 B）**：擴大屋脊抓點搜尋並允許額外下降 4 mm。
- **滑移追蹤＋二次觀測守衛版（代號 G2）**：新增抓點重試（0 mm 額外降爪，避免碰桌）、二次觀測淨空守衛與滑移重對準。
- **滑移追蹤＋指墊平移版（代號 G4）**：於 G2 基礎上，在單向轉動受阻時允許微幅平移指墊（55 筆模型僅於 `9322-58` 觸發，平移 `6.436 mm` 後翻正）。

| 視覺模型來源（兩者示範與重建版本不同，各自獨立對照） | 基準版（A） | 降爪抓點版（B） | 二次守衛＋追蹤版（G2） | 整合指墊平移版（G4） |
|:---|---:|---:|---:|---:|
| [55 筆右側示範主模型](docs/advanced-level/house-grasp-review.md#整合版實測) | 86 / 96 | 87 / 96 | 90 / 96 | **90 / 96** |
| [7 筆獨立重建流程驗證模型](docs/advanced-level/house-seven-recheck.md) | 85 / 96 | 82 / 96 | 88 / 96 | **88 / 96** |

![55 筆模型逐題結果，綠圓通過，黃菱形僅線速未過，紅叉未放妥，外圈為碰桌](docs/advanced-level/evidence/side-results-55.svg)
![7 筆模型逐題結果，四個版本各 96 題](docs/advanced-level/evidence/side-results-7.svg)

**關於早期實測的 79 → 89/96**：較早的 [PR #74 階段報告](docs/advanced-level/house-side-recovery.md)記載了從最早期側推版本到引入起推限幅與收尾修正的進展（承重 `79 → 89/96`，含線速 `75 → 85/96`）；上表的 `A/B/G2/G4` 則是在該修正基礎上進一步重測與整合抓點／追蹤改良的獨立對照，各組分母未混算。

[55 筆逐題表](docs/advanced-level/evidence/advanced55-cases.csv) · [7 筆逐題表](docs/advanced-level/evidence/advanced7-cases.csv) · [跨平台（Windows vs. Linux）複測](docs/advanced-level/evidence/g2-platform-pairs.csv) · [接觸與文獻研究依據](docs/advanced-level/house-manipulation-literature.md)

</details>

---

## 已知限制與評分口徑

1. **獨立分母與無私榜成績**：Entry 公開 50 題、配對 12 題、移盒 54 題，與 Advanced 直立保留 30 題、雙旋轉 48＋21 題、側倒開發 96 題及新擺位 48 題皆各自計算，不合併為單一總分；所有數值為模擬器實測，未包含課程私有評測榜。
2. **視覺與感測前提**：策略依賴固定前視 640×480 RGB、顏色與輪廓分割及固定抓放時序，未測試強遮擋、移動相機、未知顏色材質或實體機械手臂。
3. **取捨與剩餘瓶頸**：`VisualIL v4` 雖將閉爪前指尖碰桌由 `15/20` 降至 `0/20`，但也提高放手瞬間短暫離地落差（詳見[固定方向基準](docs/advanced-level/house-assembly-baseline.md)）；側倒新擺位主要剩餘瓶頸為起推前淨空與軸向誤差攔截（6/8 失敗）。
4. **私有資源權限**：團隊 GitHub 倉庫與 Hugging Face 示範／權重目前維持私有，教師與助教需讀取授權後方可下載完整資料集與權重，詳見[資源說明](docs/project-resources.md)。

---

## 重現與協作

- **[從下載資料到重算結果](REPRODUCE.md)** · [示範覆蓋與模型誤差的配對重訓](docs/advanced-level/house-coverage-refit.md)
- **報告與資料**：[兩階段英文報告 15 頁 PDF](docs/report/report.pdf) · [報告數據重算說明](docs/report/README.md) · [模型與示範取得方式](docs/project-resources.md) · [Advanced 重現清單](docs/advanced-level/reproducibility-checklist.md) · [專案交接紀錄](HANDOFF.md)
- **程式入口**：[Entry BlockIL 訓練與推論](scripts/blockil/README.md) · [Advanced 任務與實驗文件總覽](docs/advanced-level/README.md) · [HF 整合報告（需權限）](https://huggingface.co/physical-ai26-course-project/physical-ai26-course-project/blob/main/docs/report/report.pdf)

<details>
<summary><b>展開小組分工索引與工程驗證文件</b></summary>

#### 分工與進度
[文件總覽](docs/README.md) · [Entry 依工作找文件](docs/entry-level/README.md#依工作找文件) · [雙人進度圖](docs/entry-level/progress/physical-ai-execution-plan.md) · [驗收細項](docs/entry-level/tasks.md) · [驗收問題](docs/entry-level/progress/physical-ai-execution-explained.md) · [協作規則](AGENTS.md)

#### 環境與工程驗證
- [課程安裝指南](docs/getting_started.md) · [本機環境盤點](docs/entry-level/execution-readiness.md) · [整合矩陣](docs/entry-level/integration-matrix.md)
- [工程對齊](docs/entry-level/engineering-alignment.md) · [入盒判定](docs/entry-level/toy-blocks-success.md) · [橋形碰撞](docs/entry-level/bridge-collision.md) · [關節阻尼](docs/entry-level/damping-replay.md) · [RMPflow 避牆](docs/entry-level/rmpflow-wall-test.md)
- [位置取樣](docs/entry-level/position-sampling-proposal.md) · [速度、成功率、流暢度與動態適應實驗設計](docs/entry-level/experiment-protocol.md)

</details>

---

## Course framework

> **Note:** Below is the original HCIS-Lab course framework reference. Our team extended it with a fourth task (`HCIS-HouseAssembly-SingleArm-v0` / `House Assembly`) and a fourth data-verification axis (`RelativePoseAxis` under `packages/data_verification/src/data_verification/axes/relative_pose/`), while keeping all original templates unmodified.

This repository provides a simulation-based learning framework for robot manipulation, covering three baseline pick-and-place tasks plus our custom House Assembly task. It includes tools for recording demonstrations in Isaac Lab using a state machine or keyboard teleoperation, verifying collected datasets, training imitation-learning policies with LeRobot, and evaluating trained policies using a rollout script.

> **Platform:** Linux with an NVIDIA GPU (Windows D3D12 launch notes are documented in [reproducibility-checklist.md](docs/advanced-level/reproducibility-checklist.md)). Simulation runs on the host in the simulator environment (`make install-sim`, `make launch-sim`), or optionally in a Docker container; training and data verification run in the general environment.

**Start here: [Getting Started](docs/getting_started.md).** It walks through the whole pipeline (setup, recording, verification, training, evaluation, and diagnosis) and links to the detailed guides below.

## Python environments

The two [uv](https://docs.astral.sh/uv/) environments keep Isaac Sim's dependencies separate from training and verification. The [general environment](pyproject.toml) uses NumPy 2.x from [uv.lock](uv.lock) and pins PyTorch 2.7.0. The [simulator environment](requirements-sim.txt) pins NumPy 1.26.0 and the CUDA 12.8 build of PyTorch 2.7.0 (`2.7.0+cu128`).

| | General environment | Simulator environment |
|---|---|---|
| Folder | `.venv` | `.venv-sim` (or the Isaac Lab container) |
| Created by | `make install-gen` | `make install-sim` |
| Activated by | `make launch-gen` (a new shell; `exit` leaves it), or `source .venv/bin/activate` | `make launch-sim` (a new shell; `exit` leaves it), or `source scripts/sim_env.sh` |
| Prompt starts with | `general` | `simulator` |
| Used for | `lerobot-train`, `lerobot-dataset-viz`, `scripts/store.py`, `hf`, `make test` | `scripts/datagen/generate.py`, `scripts/teleop.py`, `scripts/rollout.py`: everything that starts Isaac Sim |

`uv run` inside the simulator shell still uses the general environment, and prints a harmless `VIRTUAL_ENV ... does not match` warning. Setup is described in [Getting Started §3](docs/getting_started.md#3-step-0-set-up-the-machine).

<details>
<summary><b>Course pipeline & original documentation table</b></summary>

### Pipeline

| Step | Runs in | Guide |
|---|---|---|
| 0. Set up the machine | General and simulator environment | [Getting Started §3](docs/getting_started.md#3-step-0-set-up-the-machine) |
| 1. Choose a task | – | [Getting Started §4](docs/getting_started.md#4-step-1-choose-a-task) |
| 2. Record demonstrations | Simulator environment | [Data Collection](docs/data_collection.md) |
| 3. Inspect and verify the dataset | General environment | [Dataset Visualizer](docs/lerobot_dataset_visualizer.md), [Data Verification](docs/data_verification.md) |
| 4. Train a policy | General environment | [LeRobot Training](docs/lerobot_training.md) |
| 5. Evaluate the policy | Simulator environment | [Rollout](docs/rollout.md) |
| 6. Diagnose and iterate | General environment | [Getting Started §9](docs/getting_started.md#9-step-6-diagnose-and-iterate) |

### Documentation

| Document | Content |
|---|---|
| [Getting Started](docs/getting_started.md) | End-to-end walkthrough, key terms, setup, repository layout |
| [Data Collection](docs/data_collection.md) | State machine, keyboard teleoperation, adjustable settings, recorder |
| [LeRobot Dataset Visualizer](docs/lerobot_dataset_visualizer.md) | Inspecting recorded episodes |
| [Data Verification](docs/data_verification.md) | The verification store and the three baseline generalization axes (extended by our `RelativePoseAxis`) |
| [Object Poses: Object Position](docs/object_pose.md) | Axis Object Poses: where the objects start |
| [Image Augmentations: Lighting](docs/image_augmentation.md) | Axis Image Augmentations: light intensity and color temperature |
| [Object Properties: Referencing Objects by Color](docs/object_property.md) | Axis Object Properties: how the task text names the objects |
| [LeRobot Training](docs/lerobot_training.md) | Training flags, multi-GPU, checkpoint layout |
| [Rollout](docs/rollout.md) | Rollout flags, eval files, policy input and output contract |
| [Adding a New Task](docs/adding_new_task.md) | Writing and registering a self-defined task |

</details>

## License

The physical-ai26-course-project team's original contributions are licensed under the [MIT + NO CLAUDE License (MITNC-1.0)](LICENSE). Section 2 defines the excluded parties and uses. Commercial use by other licensees is permitted subject to the license terms.

The [HCIS-Lab course framework](https://github.com/WildPig2077/physical-ai26-course-project/tree/99327bfdbab576536b0250055b45ba6d5448d718) retains its [MIT license](LICENSE-HCIS-Lab). In files derived from that framework, MITNC-1.0 applies only to the team's original additions. Third-party assets and dependencies retain their respective licenses.
