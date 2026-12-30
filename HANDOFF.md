# Physical AI 專案交接

[回專案首頁](README.md) · [文件總覽](docs/README.md) · [交接歷程](https://github.com/WildPig2077/physical-ai26-course-project/commits/main/HANDOFF.md) · [待合併的工作](https://github.com/WildPig2077/physical-ai26-course-project/pulls)

**12/30 14:32（臺灣）｜[英文報告影片](https://github.com/WildPig2077/physical-ai26-course-project/releases/download/showcase-20261230/video-gpt-realtime-2.1-captioned.mp4)**　兩階段合併為 2 分 47 秒的 1080p60 影片，採用 GPT-Realtime-2.1 合成英文旁白及 46 段內嵌字幕。Release 附件 SHA-256 前綴 `df457e49fb78` 已與本機成片核對。影片沿用實驗代號，對照結果見[首頁](README.md)。下載需有私有庫讀取權，交件前請確認教師與助教能存取。

**12/30 14:00（臺灣）｜[閱卷與重現](REPRODUCE.md) · [英文報告](docs/report/report.pdf)**　[Entry 新八題](docs/entry-level/paired-audit/README.md)的粗網格涵蓋從 5/8 增至 8/8，兩版都 8/8、第 1,522 步入盒，與公開 50 題分開。[Advanced 各 44 筆重訓](docs/advanced-level/house-coverage-refit.md)補足一個相對位置格，五個未參與兩次擬合的案例未顯示穩定改善。[原 30 題末段速度](docs/advanced-level/house-heldout-v4.md#同一個末段視窗的速度門檻敏感度)另算嚴格小於 10 mm/s 時為 23/30 個視窗，原判定未改。私有庫新增[資料卡與教師參考檔](docs/project-resources.md)，三處閱卷權限須個別確認。

**本機驗證。** 教師原始 29 組抓取命令重建均與紀錄逐位元一致，另重錄最小批次 2/2，3,230 列動作及九維關節觀測一致，兩台相機各 3,230 幀逐幀比較均有細微差異。54 回合移盒使用舊軌跡重算，未在新入口重跑。英文報告 15 頁與 HF 副本已下載核對，17 項報告及 24 項模型、實測與展示測試通過。

**大型產物處理。** 已關閉 [#82](https://github.com/WildPig2077/physical-ai26-course-project/pull/82)，未合併其 `outputs/`、忽略規則或本機日誌。採用的七筆重建示範共七個檔案和模型均與 [HF 指定版本](docs/project-resources.md)核對。原分支、歷史與當時的 RGB Release 仍保留，這次未刪除或改寫他人的封存。課程 §7.2 要求避免把資料或權重提交到 Git，後續請從 HF 取得資料及模型。

**12/30 13:46（臺灣）｜[英文報告](docs/report/report.pdf)以控制方式與示範數區分實驗**　[名稱對照](docs/report/README.md#報告名稱與實驗紀錄對照)保留查回原始版本與案例的方法。移橋 55 mm 用平滑軌跡，直立保留集用提高 5 mm 的抓取。側倒新擺位的兩個控制器仍各為 40/48，這批沒有觸發指墊平移。報告測試 16 項通過，15 頁、9 個私有連結和逐題資料不變。本次只改報告呈現，沒有新模擬。校內版仍需填入分工比例並確認閱卷權限。

**12/30 13:21（臺灣）｜[直接展開 24 組對照](docs/showcase/directions.md)**　這台電腦的 Chrome 攔截了 GitHub 的版本附件網域。首頁新增不需下載的 9324-68 與 69 例子，完整對照可並排查看 G4 全部 48 題。依[初始條件](docs/advanced-level/evidence/side-transfer-inputs.csv)配對，17 組皆過、6 組只過一邊、1 組皆未過。這是 40/48 的另一種拆法，每題只做一次。已有專案副本者可直接開啟 `docs/showcase/explore.html`。後續改動需保持圖片、題號、物理終局與相機取樣步數分開核對。

**12/30 13:06（臺灣）｜[下載離線展示](https://github.com/WildPig2077/physical-ai26-course-project/releases/download/showcase-20261230/explore.html)**　Chrome 會把 GitHub 的 Raw 連結顯示為原始文字。首頁與使用說明現在指向[組內 Release](https://github.com/WildPig2077/physical-ai26-course-project/releases/tag/showcase-20261230)的 `explore.html` 附件。下載後與 [#83](https://github.com/WildPig2077/physical-ai26-course-project/pull/83) 的主線檔案一致，SHA-256 開頭為 `47f9daa685d6`。日後重建互動頁若內容改變，請另發新版本，同步更新這兩個下載入口與雜湊。所有資源仍需組內權限。

**12/30 12:51（臺灣）｜[互動版](docs/showcase/README.md)** 提供兩段影片、12 組視覺配對、54 個移盒起點、48 題新擺位和每版各 96 題的開發回合。所有資料內嵌，只有主動點選外部連結才需要網路。13 個離線測試及同環境逐位元組重建比對已通過。已用 Chrome 測試雙片續播、跳轉、切換模型和同擺位改變倒向。手機寬度下加大題號。

**12/30 12:41（臺灣）｜[48 題逐步影像](docs/showcase/media/strips/SOURCE.md)** 共 371 幀，從 55 筆 G4 實測讀回，存檔步與相機更新步分開記錄。40 題在第 1,178 步通過，最後的影像只反映第 1,080 步，終局判定以物理紀錄為準。兩個版本的成敗比較已確認開發題新增 7 題、退步 3 題。

**12/30 12:34（臺灣）｜[兩階段報告與實驗](https://github.com/WildPig2077/physical-ai26-course-project/pull/80)已合併。** [首頁](README.md)將 Entry 公開設定、Advanced 直立保留集、側倒新擺位分開說明。兩段[前視相機動畫](docs/showcase/media/SOURCE.md)附逐幀來源。[G4 診斷圖](docs/showcase/media/transfer/SOURCE.md)涵蓋新擺位所有 8 題失敗與 2 題短暫碰橋。可在首頁展開各版本的定義，點選 54 個移盒回合查閱雙相機末幀。

**12/30 12:28（臺灣）｜[英文報告](docs/report/report.pdf)已完成。** 兩階段合為 15 頁，含 9 個資源連結。[報告與重算方式](docs/report/README.md)及[組內私有鏡像](docs/project-resources.md)都能取得相同的去識別版本。已從 Hugging Face 重新下載並核對完整檔案，PDF 的 SHA-256 開頭為 `09a8190a81d4`。另將 Git 中的報告程式與兩階段證據匯出至新目錄，離線重建得到相同的 PDF，報告生成程式 16 項測試通過。

**開發題改善，新擺位未見提升。** [事前固定的 48 題](docs/advanced-level/house-side-transfer.md)中，A 和 G4 的放妥與原判定同為 40/48，8 題失敗完全重合。6 題未開始推，1 題推後仍側倒，1 題有承重卻偏移超標。另有 2 題通過但曾有手指碰橋。四批都在同一台 L40S 完成，已核對備份並釋放該機。[55 筆的開發題](docs/advanced-level/house-grasp-review.md#整合版實測)共 384 回合，A、B、G2、G4 各 96 題，放妥 90、92、95、96 題，含線速的原判定通過 86、87、90、90 題。

**怎麼判讀。** [直立保留集](docs/advanced-level/house-heldout-v4.md) 30/30。G4 在 9322 的 58 平移指墊 6.436 mm 後成功。其餘三筆相對 G2 的原判定變動都未觸發此修正。[七筆示範模型](docs/advanced-level/house-seven-recheck.md)四版各 96 題。放妥 92、92、95、96 題，原判定通過 85、82、88、88 題。兩份模型各 384 回合，均從逐題表重算一致。歷史 89/96 使用較早的控制版本，不與新批相加。

**雲端核對。** 最後兩台 L40S 的 8 份封存檔與 384 回合軌跡已逐份核對 SHA-256。三台臨時機的全時段用量依序為 3.310、1.310、1.300 Credits，合計 5.920，均已釋放。保留的常駐機另計。

## 接續工作

- 已完成兩份模型的四批對照和獨立新題。G2 的 [Windows 和雲端](docs/advanced-level/evidence/g2-platform-pairs.csv)回歸都是 90/96，6 題成敗不同。新題、兩份權重、不同平台各自報告分母。
- 統一英文報告使用[組內私有資源](docs/project-resources.md)。依課程 §6.4，公開可讀連結是要求之一。本組保留私有，由組員處理助教存取、署名與貢獻百分比。另依校方公告確認影片與繳交平台。
- 要重算歷史 21 題偏航補格，請使用 [#78](https://github.com/WildPig2077/physical-ai26-course-project/commit/e3c20af80bba54a9c29dbac65a594bc957a1864b) 的評測來源（`d3a3b2c1ed74`）。供直立保留集使用的後續 `--cases` 版本雜湊不同。

<details>
<summary>12/30 各階段紀錄與前一天的交接</summary>

> **[12/30 實測進度與待驗收項目](https://github.com/WildPig2077/physical-ai26-course-project/pull/80)**　看最新時間、抓取與扶正對照、接觸異常和雲端批次。實驗中的小批結果與下方已合併的 96 題分開統計。

目前已接續 [#78 的七筆示範重建](https://github.com/WildPig2077/physical-ai26-course-project/pull/78)及 [#79 的抓取高度對照](https://github.com/WildPig2077/physical-ai26-course-project/pull/79)。[試驗分支交接](https://github.com/WildPig2077/physical-ai26-course-project/blob/codex/advanced-grasp-verified/HANDOFF.md)與[分段提交](https://github.com/WildPig2077/physical-ai26-course-project/pull/80/commits)保留回查資料。第 70 題能完成堆疊，但較深抓取曾有兩步左指碰桌。各版本分開驗收，勿將不同版本成功的題目合計為同一個模型的成功率。

Entry [組內去識別版報告](https://huggingface.co/physical-ai26-course-project/physical-ai26-course-project/blob/e228a6d3f188b628e18d804dd9687abb51843c8a/docs/entry-level/report.pdf)已讀回比對，和 [GitHub PDF](docs/entry-level/report.pdf) 相同。Hugging Face 模型庫維持私有。

**12/30 11:23（臺灣）｜#78、#79 四批已齊。** 原 55 筆模型[96 對完整回讀](docs/advanced-level/house-grasp-review.md)共驗 3,822 張排程影像，承重 90/96 → 92/96，含線速的原判定 86/96 → 87/96。9322 額外重測分開保留。G4 在 9318 為 24/24，其餘待驗。另以 [`84fb202` 預先固定的 48 題](docs/advanced-level/house-side-transfer.md)在同一台 L40S 上開跑，目前不列分數。

**12/30 11:18（臺灣）｜新擺位試驗已事先固定。** 開發題仍在回歸，另外先存[48 題輸入及評測規則](docs/advanced-level/house-side-transfer.md)，在相同 L40S 上用原 55 筆權重比較 #78 與 G4。使用種子 9324、9325，每版各 24 個家族、每組兩個倒向。這份計畫不含結果。

**12/30 11:11（臺灣）｜側倒第 58 題與整批回歸。** [#78、#79、G2 同三批雲端實測](docs/advanced-level/house-grasp-review.md)的原判定分別為 64/72、65/72、68/72，承重 66/72、68/72、71/72。Windows 9318 另有 23/24 通過，77 超過線速門檻。已附[第 58 題的相機影像、曲線與三版補丁](docs/advanced-level/house-grasp-review.md#第-58-題的定向對照)。其餘種子、G4 與七筆模型待整批核對。所有交付資源保持私有，課程 §6.4 的公開可讀條件未滿足，組員自行處理助教授權。

**12/30 10:57（臺灣）｜直立保留集已完成。** 原 55 筆 VisualIL v4 固定方向、只變初始 XY，[獨立 30 題全數達標](docs/advanced-level/house-heldout-v4.md)，重建命令與實際紀錄逐步相同。上次中斷的 17/18 另列，不能將兩批相加或據此調參。組員 #82 的七筆權重已核對，正另外複測側倒開發題。


**12/30 11:01（臺灣）｜側倒開發題。** 原 55 筆版[三批配對](docs/advanced-level/house-grasp-review.md)的原判定 #78 為 64/72、#79 為 65/72。在 9318 和 9322 這 48 題相同情境，#78、#79、G2 分別達到 44、45、47 題。9322 第 58 題另以指墊平移成功，完整 G4 批次待核。

**先前三階段紀錄｜抓取與扶正。** [最新進度看 #80](https://github.com/WildPig2077/physical-ai26-course-project/pull/80)。原 55 筆 v4 固定權重，[GlowsAI 的 9322、9323 兩批](docs/advanced-level/house-grasp-review.md)比較 #78 與 #79。持續承重 44/48 → 46/48，含線速的原判定 42/48 → 43/48。新增 9322 的 70 和 9323 的 62，9323 的 69 承重但線速超限。70 左指碰桌 1 步，58 和 77 仍未能交接。9318、9321 未計入。

**整合版前後對照。** [Windows 同順序的 8 題](docs/advanced-level/house-ridge-tracking.md)由 7 題通過稽核提高至 8 題。第 68 題接在第 56 題後，實測關節重建的最小淨空 4.535 mm，未達 5 mm。讓兩種側推都[重查第二次觀測](docs/advanced-level/house-pixel-margin.md)後提高到 6.671 mm，其他 7 題的實測軌跡雜湊均相同。選項預設關閉，尚待完整 96 題回歸。七筆 v4 和 55 筆 v4 各自報告。

Entry 的[去識別版報告](https://huggingface.co/physical-ai26-course-project/physical-ai26-course-project/blob/e228a6d3f188b628e18d804dd9687abb51843c8a/docs/entry-level/report.pdf)已放入組內私有模型庫，讀回與 [GitHub 版本](docs/entry-level/report.pdf)相同。這是第一階段當時的交付狀態。12/30 已另行上傳[三份模型與四組訓練資料](docs/project-resources.md)，逐一核對內容及原手動集版本。倉庫皆需授權，未對外公開。

**上一輪：2026-12-29 21:50（臺灣）收檔。** [視覺補推實測](docs/advanced-level/house-tip-assist.md#完整批次實測)已回讀，效果未定。 本輪已收檔，沒有排隊中的實驗。**要重現已發表的 96 題，請用 [#74 修正版](https://github.com/WildPig2077/physical-ai26-course-project/commit/550aaf4c9a745050f4368373f79a3f7e6aeb4061)**。若以承重完成為優先，首版仍值得保留。兩版使用相同的 VisualIL v4 權重。後續 [#75](https://github.com/WildPig2077/physical-ai26-course-project/pull/75) 和 [#77](https://github.com/WildPig2077/physical-ai26-course-project/pull/77) 的定向試驗均獨立記錄，未套用為預設控制器，也沒有重新訓練。

**整批回歸先看版本。** [G1 在 L40S 的 9323](docs/advanced-level/house-grasp-review.md#整合版實測)承重 24/24，原判定 20/24。第 77 題翻正並完成。G2 在 Windows 的 9322 兩項均為 24/24，雲端第 58 題仍未翻正。兩台機器、兩個版本的數字分開報告。

</details>

### 組員交接的歷史快照

下列「已停止」和「尚待」描述 #78、#79 當時的狀況。最新進度和不同權重的重測請看本頁開頭。

**2026-12-30 抓取候選已整理（試驗分支，未合併）。**
`feat/advanced-grasp-candidate` 從 `77dfe82` 依序套用既有搜尋、降爪與提前閉爪差異檔，
[200 項離線測試通過](docs/advanced-level/house-grasp-candidate.md)。
在這個分支使用 `--refined-handoff` 即採用新候選；原版對照須使用未套用差異檔的程式副本。
尚待同批物理配對，不更新歷史 96 題主表。原教師與新資料錄製由另一分支獨立進行。
新 v4 已在資料重建分支凍結；本候選已加入明確雜湊及控制時序核對，合併相關測試共 217 項通過，
9322 第 68–71 題首次對跑，對照與原候選均成屋、承重 3/4；第 70 題候選最高只抬升 6.27 mm，
失敗封包與 `9059cf1` 程式保留。原先成功的三題未退步。另提出預設關閉的額外降爪 2 mm，
固定沿脊與閉爪時序，離線間隙通過。額外 2 mm 實測抬升至 176.98 mm，無兩指互碰，
但開爪後移出橋面並側倒，仍未成屋。原失敗來源與封包保留；下一檔額外 4 mm 的離線間隙通過，
270 項相關測試通過。額外 4 mm 單跑於 1,177 步成屋承重，已完整稽核；
首批因 exit 143 缺整批摘要，保留為部分診斷；新的完整四題重跑 exit 0 並稽核通過，
原判定與撤手承重皆 3/4 → 4/4，第 70 題補回、原成功三題未退步。
9323 只完成對照（承重 3/4、原判定 2/4），候選尚未執行。本輪已停止，無排隊實驗。
選項預設仍為 0，正式保留集與完整側倒回歸未執行。

**2026-12-30 本機重建已開始（試驗分支）。** 歷史資料與權重未在本機指定位置，
先以新批次重建資料流程。[環境與幾何驗證](docs/advanced-level/house-local-rebuild.md)
已完成 198 項離線測試、Windows 原生幾何正反例，以及 1 筆新示範的雙相機與動作回讀；
該筆 775 列原命令重播的末段成功與物理支撐均通過。
八次嘗試小批已完成：教師末段成功 7/8，保存七筆並通過完整影片與動作回讀、切分檢查；
失敗第 4 次只有日誌，尚無物理歸因。七筆物理重播均通過，新 v4 已凍結（雜湊開頭 `8437a65b151e`）；
固定 20 題自主開發評測已完成：成功與末段物理支撐均 20/20，完整核對 14,760 張 RGB。
這批是直立、固定朝向的既有開發案例。[候選 PR #79](https://github.com/WildPig2077/physical-ai26-course-project/pull/79)
另完成 9322 四題新模型配對，原判定與承重皆 3/4 → 4/4；與歷史 96 題分開。
9323 候選、完整側倒回歸與正式保留集仍待驗收。本輪已停止，無排隊實驗。
扶正執行與稽核已支援明確指定新權重雜湊及任務時序檢查，預設仍要求歷史權重；相關 114 項測試通過，
使用方式見同一份[本機重建說明](docs/advanced-level/house-local-rebuild.md#新模型如何接到扶正實驗)。
本機逐段進度與原始產物見 `outputs/advanced/local-rebuild/PROGRESS.md`。
這段工作不更新下方歷史主表的分數。

| 工作 | 已確認 | 接手時先做什麼 |
|---|---|---|
| 選擇版本 | [三版共用的 72 題](docs/advanced-level/house-side-recovery.md#優先看承重時該選哪一版)承重分別為原版 61、首版 69、修正版 67。9321 兩次都承重的分別為 18、24、23 題，各 24 題。 | 重現主表用修正版。若要決定下一版控制器，先讓候選在相同批次對跑，確認原先能完成的題目沒有退步。首版尚無 9323 全批結果。 |
| 扶正 | 9321 新一批承重 24/24，原判定 22/24。第 75 題在第 269 步已翻正，整批未觸發補推。 | 若要驗證補推，先確認未介入時確實會失敗，且兩版第 270 步以前的實際命令與物理紀錄吻合。只看成屋率無法判定補推有效。 |
| 夾持 | [第 62 題擴大搜尋、第 70 題降爪並提前閉合](docs/advanced-level/house-bridge-search.md#換成同批四題會怎樣)後，各自的四題小批均 4/4 承重。 | 第 62 題有一步在持續閉爪前碰頂，第 70 題重現同一條成功軌跡。若要採用，應檢查起步不同時能否穩定夾持，勿把失敗回合當成成功示範。 |
| 評估與報告 | 先看撤手後持續承重，另列含線速判定。側倒結果來自模仿學習加視覺與幾何控制，未使用 RL。 | 需分開引用主表、重跑及定向試驗。未測試的組合與正式保留集均留白。 |

## 可引用的結果

以下為本組的固定實測值。不同列的任務與分母各自獨立，均未代表課程私有評測成績。

| 任務與版本 | 結果 | 回查 |
|---|---|---|
| Entry · BlockIL v1 | 公開場景 50/50 入盒。移盒診斷 54/54 入盒、52/54 通過額外穩定檢查。開爪位置幾乎不隨盒移動。 | [報告](docs/entry-level/report.pdf) · [公開逐題表](docs/entry-level/blockil/public50.csv) · [移盒逐題表](docs/entry-level/blockil/box54.csv) |
| Advanced · 直立起步 | 固定方向 v4 在本機、GlowsAI 各 20/20。兩件都旋轉時，前視原版 47/48，另測覆蓋缺口 20/21。 | [固定方向](docs/advanced-level/house-assembly-baseline.md) · [方向泛化](docs/advanced-level/house-xy-yaw-d-seeds.md) · [補測](docs/advanced-level/house-xy-yaw-gaps.md) |
| Advanced · 直立保留 | 55 筆 v4 在 30 個 XY 擺位上 30/30，中位 12.30 秒。未與開發題合計。 | [完整核對](docs/advanced-level/house-heldout-v4.md) |
| Advanced · 側倒開發，本輪 | 固定 55 筆權重，A、B、G2 持續承重 90、92、95 題，原判定 86、87、90 題，各 96 題。 | [相機、接觸與批次稽核](docs/advanced-level/house-grasp-review.md) |
| Advanced · 側倒開發，歷史版 | 48 個位置與偏航組合各測兩個倒向。原版到修正版，承重由 **79/96 增至 89/96**，原判定由 **75/96 增至 85/96**。5 題未翻正，2 題抓姿被拒。 | [完整判定、逐題證據與重現指令](docs/advanced-level/house-side-recovery.md) |

**讀分數時先看分母。** 9321 原八題是先前未通過原判定的子集。原本兩題已承重，修正版補回六題，承重 2/8 → 8/8，原判定 0/8 → 7/8。四批 96 題為開發擺位，包含已看過的 9323。課程 §2.2、§6.4 要求自訂任務與改進評估，以下兩個判據由本組設計。

- [承重完成](scripts/diagnostics/house_righting/completion.py)要求最後 30 步持續對齊、開爪撤手，紅頂由綠橋支撐，綠橋由桌面支撐，紅頂不靠桌面，手臂不再接觸兩物。
- [原判定](packages/simulator/src/simulator/tasks/house_assembly/success.py)保留兩物連續 30 步的線速各低於 15 mm/s 等條件。四題已承重但紅頂超速。這批末速未用於 v4 擬合，未測過用這些回合重新訓練的效果。

## 從哪裡開始重現

1. 先看[環境與重現清單](docs/advanced-level/reproducibility-checklist.md)及[重設和配對規則](docs/advanced-level/house-assembly-protocol.md)。保留程式版本、任務、起步設定、種子和輸出目錄。比對使用批次種子、題號及家族編號，單看題號無法定位擺位。
2. [VisualIL v4](docs/advanced-level/house-visual-il.md)用 55 筆示範，權重 SHA-256 開頭為 `db42e1aff668`。程式預設訓練 v1，重訓 v4 須指定 `--version 4`。側倒任務另用視覺與幾何控制器，不能把完整任務的表現當成單一模型的成功率。
3. [主實驗](docs/advanced-level/house-side-recovery.md)使用 Isaac Sim 5.1.0、60 Hz 物理、30 Hz 雙相機。原版用 `--gate-trim`，首版再加 `--recovery`，修正版再加 `--refined-handoff`。重跑後以[逐回合稽核](scripts/diagnostics/house_righting/audit.py)與[配對程式](scripts/diagnostics/house_righting/recovery_compare.py)核對。
4. Git 內有程式、摘要和去識別逐題表。完整重播需組內保管的權重、原始軌跡和影像。請勿將個人資訊、登入資料、原始資料包或權重寫入 GitHub。

**沒有 GPU 也可核對數字。** 從專案根目錄執行下列指令，第一行重算 48 組相反倒向，第二行檢查 401 筆離線回查。兩者只讀取 Git 內的資料。要核對物理量與命令仍需原始封包。

```bash
python -B -S -m scripts.analysis.house_side_families
python -I -B -S scripts/analysis/house_tip_screen.py --check docs/advanced-level/evidence/tip-assist-screen.csv
```

**原始檔交接。** 組內實驗目錄以 `outputs/advanced/improve/` 為根，`vision/v4/model.npz` 是凍結權重，`side8/cloud/<批次>/` 含 `trial.json`、`summary.json` 和每回合的 `epNNN/trace.npz`、影像與結果。用 [9321 重跑表](docs/advanced-level/evidence/side-repeatability-9321.csv)的軌跡雜湊核對封包。主表與後續試驗使用不同控制版本，請依該次紀錄使用對應程式副本。

## 實驗紀錄

| 日期（臺灣） | 完成的工作 | 證據和版本 |
|---|---|---|
| 12/30 | 凍結 #78、#79，原 55 筆 v4 本機複測 8 對。修正原始碼環境啟動、補驗高度與版本紀錄。 | [9322](docs/advanced-level/evidence/target55-9322.csv) · [9323](docs/advanced-level/evidence/target55-9323.csv) · [幾何正反例](docs/advanced-level/evidence/launcher-source-geometry.json) |
| 12/30 | 本機重建：八次嘗試保存七筆，回讀與物理重播均通過；新 v4 完成直立開發 20/20，完整 RGB 稽核通過。與歷史側倒 96 題分開。 | [本機重建與限制](docs/advanced-level/house-local-rebuild.md) · [七筆回讀](docs/advanced-level/evidence/local-rebuild-batch08.json) · [重播](docs/advanced-level/evidence/local-rebuild-batch08-replay.json) · [擬合](docs/advanced-level/evidence/local-rebuild-v4-training.json) · [20 題逐題表](docs/advanced-level/evidence/local-rebuild-v4-dev20.csv) |
| 12/29 | 9321 新一批承重 24/24，原判定 22/24。第 75 題在第 269 步已翻正，整批未觸發補推。 | [完整批次](docs/advanced-level/house-tip-assist.md#完整批次實測) · [第 75 題紀錄](docs/advanced-level/evidence/tip-case-75.csv) |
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
