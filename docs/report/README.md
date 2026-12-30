# Entry 與 Advanced 期末報告

**[閱讀英文期末報告（PDF，15 頁）](report.pdf)**　這份組內版已去識別。校內繳交請依[文末說明](#校內繳交)在本機製作具名版。

[產生報告](../../scripts/advanced/build_unified_report.py) · [離線測試](../../tests/test_build_unified_report.py) · [模型與資料連結](resources.json) · [圖表資料](assets/measurements.json) · [Advanced 逐題紀錄](../advanced-level/evidence/)

本目錄收錄兩階段共用的英文報告與重建素材。第 1–2 頁定義任務與判分，第 3 頁說明資料蒐集，第 4–5 頁說明學生模型及訓練，第 6–13 頁列出實驗，第 14 頁討論限制，第 15 頁列出分工和資源。

**存取限制**　課程 §6.4 要求提供公開可讀的資料集、最佳權重與程式庫連結。團隊 GitHub、Hugging Face 資料集和模型均維持私有，與該公開要求有差異。教師及助教須取得讀取授權，團隊另行處理。PDF 內的連結、下列指令和範例都不會授權或傳送邀請。

## 報告名稱與實驗紀錄對照

報告以示範數、動作或控制條件區分實驗。下表供查詢程式參數、原始檔名與逐題紀錄，代號在不同任務中各自編排。

| 頁次及實驗 | 報告名稱 | 原始紀錄 |
|---|---|---|
| 3–8、15　Entry | BlockIL 以 10 或 24 筆示範訓練。公開 50 題使用 10 筆模型 | [v1、v2](../../scripts/blockil/README.md) |
| 5、9–10、14　直立堆疊 | IK baseline → Smoothed path → Quintic descent → Raised grasp (+5 mm) | [VisualIL v1、v2、v3、v4](../advanced-level/house-visual-il.md)。移橋 55 mm 用 v2，直立保留集用 55 筆 v4 |
| 11　雙物件旋轉 | 初次測試及補測各一次逾時 | [9317-31、9403-19](../advanced-level/house-xy-yaw-gaps.md) |
| 12　早期側倒對照 | Initial push、Reposition and retry | [歷史版本](../advanced-level/house-side-recovery.md)，與後續四版分開計算 |
| 13–14　側倒控制器 | Baseline push、Deeper reach、Slip tracking、Adaptive pad shift | [A、B、G2、G4](../advanced-level/house-grasp-review.md)。[新擺位](../advanced-level/house-side-transfer.md)比較 A 與 G4 |
| 13　局部檢查 | 單步碰桌、卡住後的翻轉、三題指定複測 | [9322-70、9322-58](../advanced-level/evidence/advanced55-cases.csv)、[9322-56 至 58](../advanced-level/evidence/diag-pt22.json) |
| 14　個別失敗 | Windows 撤手不足、直立中斷批次逾時 | 9318-68、直立保留集第 13 題 |

[第 8 頁新增八個配對擺位](../entry-level/paired-audit/README.md) · [第 10 頁線速敏感度](../advanced-level/house-heldout-v4.md#同一個末段視窗的速度門檻敏感度) · [第 9 頁配對重訓與逐筆誤差](../advanced-level/house-coverage-refit.md) · [獨立重現步驟](../../REPRODUCE.md)

## 重建與檢查

在倉庫根目錄使用 Python 3.10 以上和已安裝的 ReportLab、Pillow、pypdf。可在獨立虛擬環境執行以下指令。只有安裝缺少的套件需要連線。生成 PDF 和測試均可離線使用 CPU，無需 Isaac Sim 或存取權杖。

```sh
python -m pip install reportlab Pillow pypdf
python -B -m unittest discover -s tests -p test_build_unified_report.py -v
python -B scripts/advanced/build_unified_report.py --public --out outputs/advanced/report/team-preview.pdf --heldout docs/advanced-level/evidence --cloud55 docs/advanced-level/evidence --cloud7 docs/advanced-level/evidence
python -B scripts/advanced/build_unified_report.py --public --final --out outputs/advanced/report/team.pdf --heldout docs/advanced-level/evidence --cloud55 docs/advanced-level/evidence --cloud7 docs/advanced-level/evidence
```

- `--public` 產生去識別組內版，省略姓名和比例，資源仍需讀取權。預覽標示 `REVIEW COPY`。相同輸出檔名會被拒絕，重跑時請更換檔名。
- `--final` 代表團隊的實驗證據檢查。直立 30 題、兩個模型各四版的側倒實測、G2 與 G4 命令對照、獨立的 48 題轉移測試及診斷、九個資源連結缺一不可。組內定稿標示 `TEAM COPY`。這項檢查無法確認讀者的帳號權限或校方是否接受私有連結。
- 上述指令明確指定倉庫內的證據目錄，避免誤讀實驗機的暫存結果。預覽將缺少的實測標為 `Pending`，只有整批通過稽核的種子才會列入。不同列的種子未齊前不能比較成績。
- 測試會複製最小文件集合到臨時目錄，檢查頁數、資源連結、匿名性、校內欄位、不得覆寫及缺件阻擋。缺少套件會跳過整組測試。尚無雲端逐題紀錄或完整配對時，對應的整合測試會標為 `skipped`，不代表已驗收。

## 如何重算訓練與對照結果

第 13 頁的兩份模型分別對照 [55 筆](../advanced-level/evidence/advanced55-cases.csv)及 [7 筆](../advanced-level/evidence/advanced7-cases.csv)的逐題表。7 筆模型的 B 版在設定中允許額外下降 4 mm，實際採用 0/96，詳見[抓取候選與實際下降量](../advanced-level/evidence/seven-case70-audit.json)。第 14 頁使用事前固定的[48 題新擺位](../advanced-level/house-side-transfer.md)。


- 第 6 頁的 [ACT 每步損失](assets/act-loss.csv) 分成 Entry 手動、Entry 教師、Advanced 教師三組。每步合計為 L1 加上 10 倍 KL，保留原本單精度數值。每組 2,000 步，每連續 100 步取均值，橫軸標記該段的最後一步，三條曲線共 60 點。
- [BlockIL 逐回合誤差](assets/blockil-errors.csv) 以度為單位。每回合平均 1,615 步、七個關節的絕對角度誤差。依模型與切分平均 `mae_deg` 可得訓練和開發欄。訓練集的 `loo_mae_deg` 為每次留下一個擺位做預測的誤差。v2 包含 v1 全部十筆，兩版都未使用兩個獨立開發擺位訓練。
- [Entry 逐題紀錄](assets/entry-rollouts.csv) 的 `order` 是這八批的啟動先後。情境指紋比對的是初始參數與指令。先在種子 443 測得 v1 完成 12/12，凍結後才執行兩批公開設定，最後在 443 比較 v2 與移除位置特徵的 v1。v2 的離線誤差較低，兩版在 443 均於第 1,522 步完成 12/12。只有 v1 跑過主表的 50 題，不能用這 50 題比較兩版優劣。種子 42 的兩題另作 ACT 對照。
- 兩份 VisualIL v4 的 `training.json` 分別記載擬合誤差。以示範動作做正向運動學，在第 215、640 列計算預測手部 XY 和示範 XY 的歐氏距離，再跨回合取平均。第 14 頁移橋實驗屬於 v2，將 [bridge_v2](assets/measurements.json) 內工具中心點新舊位置之差投影到移橋方向，換成毫米後取四組的中位數。

若已有授權並依[組內下載說明](../project-resources.md)備妥三份 Entry 的 LeRobot 資料，可用[重新擬合工具](../../scripts/blockil/report_errors.py)從前視相機影像與動作重做第 6 頁的兩版 BlockIL 表。請將 `teacher-v1`、`teacher-v2`、`teacher-dev2` 放在同一資料夾。開發集在獨立版本，另存時可指定 `--dev`。這步才需要[影像與資料讀取套件](../../scripts/blockil/requirements.txt)。

```sh
python -B scripts/blockil/report_errors.py project-data/entry --out outputs/advanced/report/blockil-errors.csv
```

## 如何查證任務結果

| 範圍 | 證據與界線 |
| --- | --- |
| Entry | [50 題公開設定](../entry-level/blockil/public50.csv)、[12 題配對](../entry-level/blockil/paired12.csv)和[54 題移盒](../entry-level/blockil/box54.csv)分開報告。公開設定採官方三個根節點同時入盒的停止規則。持續留盒與穩定性另計。 |
| Advanced 直立 | [保留集稽核](../advanced-level/house-heldout-v4.md)只用 55 筆示範的凍結權重。完整獨立重跑為 [30 題](../advanced-level/evidence/heldout-v4-episodes.csv)，先前中斷的 [18 題](../advanced-level/evidence/heldout-v4-overlap.json)只查重複性。開發題和課程私有評測均不列入這 30 題。 |
| Advanced 旋轉 | [第一輪 48 題](../advanced-level/house-xy-yaw-coverage.md)每題各測三種姿態來源。[補格 21 題](../advanced-level/house-xy-yaw-gaps.md)只用前視原版，單獨計分。補格前已有 27 個組合格，補格後每格至少訪問一次，單次成功無法證明穩定性。 |
| Advanced 側倒 | 每個模型各跑 A、B、G2、G4，每版使用 9318、9321、9322、9323 四個種子，每種子 24 題。每版完整分母為 96。55 筆與 7 筆的示範來源及訓練程式版本有別，差異不能只歸因於筆數。9322 的[三題局部測試](../advanced-level/evidence/diag-pt22.json)及[指腹施力對照](../advanced-level/evidence/edge-physics-pt22.csv)不加入 96 題。 |
| 新擺位測試 | [事前規畫](../advanced-level/house-side-transfer.md)固定 55 筆模型、A 與 G4 兩種控制設定，使用 9324、9325 共 24 個新擺位家族，各有兩個倒向。[逐題配對](../advanced-level/evidence/transfer55-a-g4-9324-9325.csv)與[彙總](../advanced-level/evidence/transfer55-a-g4-9324-9325-summary.json)顯示兩版都在相同的 40/48 題通過原判定及落位檢查。43/48 對的完整命令相同，含全部八個失敗例。G4 未觸發指腹平移，這批未觀察到開發題上的改善。 |
| 模型與圖表 | [素材索引](assets/measurements.json)紀錄影像雜湊、模型指紋、實測夾爪開度與訓練數值。圖表重建只讀取已匯出的資料，不會重新訓練或重跑模擬。 |

[原始成功條件](../advanced-level/house-assembly-protocol.md)要求連續 30 個物理步符合幾何與放手條件，兩件積木線速都須低於 15 mm/s。60 Hz 下相當於 0.5 秒。末 30 步承重本身不足以判定成屋。

側倒的 [獨立落位檢查](../../scripts/diagnostics/house_righting/completion.py) 另要求幾何與撤手合格、桌面支撐橋形積木、橋形積木支撐屋頂、桌面未支撐屋頂，且機械手臂與兩個物件都沒有接觸。表中 `Placed` 採這個定義，`Original` 保留原始速度限制，`Speed only` 代表落位合格但原始速度未過。缺檔、非法接觸或淨空檢查未過的回合不得計入有效成功。

需要從原始軌跡重新驗證時，使用[直立驗證器](../../scripts/advanced/house_heldout_results.py)與[側倒配對工具](../../scripts/diagnostics/house_righting/compare_55.py)。產生報告時核對的是這些工具輸出的逐題 CSV 和摘要 JSON。若另有完整直立原始批次，`--raw-heldout` 可加驗批次摘要、rollout 與逐題軌跡的 SHA-256。

**第 9 頁如何重算兩個訓練集的覆蓋。** 先依[位置覆蓋流程](../advanced-level/house-coverage.md)驗證 55 筆版。另以 `house_assembly_batch08_20261230` 的 `data/` 和 `meta/` 建立獨立的 store，使用同一組規格，無需影片。下方指令假設已安裝 `data_verification` 且已下載七筆資料。

```sh
python -B scripts/store.py ingest --dataset project-data/advanced/house_assembly_batch08_20261230 --task HCIS-HouseAssembly-SingleArm-v0 --stores outputs/advanced/report/rebuild7/stores
python -B scripts/store.py verify --store outputs/advanced/report/rebuild7/stores/house_assembly_batch08_20261230 --spec docs/advanced-level/specs/object_pose.ttl docs/advanced-level/specs/relative_pose.ttl --format text --no-figures --json outputs/advanced/report/rebuild7/verify.json
```

七筆版的 [Parquet 雜湊](../advanced-level/evidence/local-rebuild-v4-training.json)以 `921f2c9973c6` 開頭。每回合第 0 列各取一次，依序計綠橋、紅頂和紅減綠的 XY。三組逐格計數與 `verify.json` 的 `checks[].axes[].coverage[].counts` 及 [coverage7](assets/measurements.json) 一致。每個格子最多三筆，三個格網都沒有達到 4、4、6 次的門檻。驗證器以結束碼 1 回報 16 個物件格和 8 個相對位置格不足，格式錯誤與警告皆為 0。兩批的錄製數、格網與實測結果不可拼接。

**第 13 頁如何核對指腹平移。** 在 `advanced55-commands.csv` 和 `advanced7-commands.csv` 中，`first_command_delta` 指兩端共同執行區間內，八維命令第一個位元不同的步次，從 1 起算。`first_arm_delta_rad` 取該步七個關節最大絕對差。`red_tilt236_delta_deg` 是第 236 步實測的屋頂傾角差，只用於事後分析。必須分開比對命令、實測狀態、前視影像和實際介入旗標。兩邊起步狀態雜湊相同時，第一張影像仍可能不同。命令出現細小差異並不能證明它單獨造成成功或失敗。

**第 14 頁如何核對跨平台結果。** 55 筆版的 G2 在 Windows 和 Linux 都通過 90/96。比對 Windows 四批 [9318](../advanced-level/evidence/diag-win-full18.json)、[9321](../advanced-level/evidence/diag-win-full21.json)、[9322](../advanced-level/evidence/diag-fullwh22.json)、[9323](../advanced-level/evidence/diag-win-full23.json) 的 `accepted_success` 與 [Linux 同題 G2](../advanced-level/evidence/advanced55-cases.csv) 的 `stacked`，共有 87 題雙過、3 題雙失、3 題只有 Windows 過、3 題只有 Linux 過。[逐題配對](../advanced-level/evidence/g2-platform-pairs.csv)和[彙總](../advanced-level/evidence/g2-platform-summary.json)的 `windows_supported30`、`linux_supported30` 均為末 30 步承重，分別通過 96/96、95/96。這項額外檢查與另含幾何、撤手和機械手臂接觸條件的 `placed` 不同。相同總分無法證明逐題重現，這項比較也無法把差異歸因於單一作業系統。

**第 14 頁的新擺位診斷。** [26 列診斷紀錄](../advanced-level/evidence/transfer55-diagnostics.csv)中，同一題可能觸發多個檢查。每個版本依題號去重後，兩題遭拒絕規劃，四題未及開始推動，一題推動後仍未扶正，一題承重完整但沿橋跨距偏移約 16.32 mm，超出 15 mm 上限。兩版都在 9324-65、9325-68 過程中有短暫指尖碰橋，這兩題均通過末窗檢查。接觸情形與任務完成分開報告。

**歷史驗證需對應當時版本。** 重新驗證第 11 頁原始補格軌跡時，使用 PR #78 版本 `e3c20af` 的 `scripts/diagnostics/house_yaw_gap_audit.py` 及相同版本的依賴。該批 `eval_house_visual_il.py` SHA-256 開頭為 `d3a3b2c1ed74`，和後續直立保留集用的 `1f165e9258c6` 不同。舊版重算的[補格 CSV](../advanced-level/evidence/xy-yaw-gap-results.csv)雜湊以 `ad5cde1c0006` 開頭。重建報告只需這份 CSV，請保留原驗證程式的來源檢查。

## 校內繳交

課程 §6.4 指定一份英文 PDF，含參考資料及附錄共至多 15 頁，兩階段須明確區分，並依序呈現上述七項內容。兩位成員需核對分工、填入真實姓名和合計 100% 的貢獻比例。組內去識別版未填這些個資。

```sh
python -B scripts/advanced/build_unified_report.py --school --out outputs/advanced/report/school-form.pdf
```

這份校內預覽在第 15 頁提供四個空白欄位。若要由程式檢核比例，使用 `--school --final --details -` 從標準輸入讀取 JSON，根鍵 `members` 為兩筆資料，每筆含 `name`、`percent`，可另填英文 `role`。中文姓名需本機 Windows 的微軟正黑體。姓名、比例、校內版 PDF 和 ZIP 均只留在本機，避免將個資放入命令列、GitHub 或 Hugging Face。

若需正式內文供手填，使用 `--school --final --fillable` 並指定另一個檔名。這份 `SCHOOL FORM` 與具名版使用同一套實驗證據檢查，保留四個表單欄位，提交前仍須補齊真實姓名與比例。手填版無法自動驗證合計。需要中文姓名時請優先使用具名產生流程，避免 PDF 檢視器的表單字型限制。

依課程 §7，將 `report.pdf` 直接放進 `<group-id>_cp.zip` 根目錄。只有校方要求時才一併附上 `video.mp4`。依 §6.3，若需要影片，兩階段合併為同一份英文簡報，總長不超過 15 分鐘。繳交平台、截止時間與影片要求依校方公告。
