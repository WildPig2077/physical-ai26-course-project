# 互動實驗與逐題回查

**[線上比較 24 組倒向](directions.md)**　·　[下載互動版 HTML](https://github.com/WildPig2077/physical-ai26-course-project/releases/download/showcase-20261230/explore.html)　·　[在 GitHub 查看檔案](explore.html)　·　[英文報告](../report/report.pdf)　·　[專案首頁](../../README.md)

登入有組內讀取權的 GitHub 帳號後，按上方「下載互動版 HTML」，用 Chrome 或 Edge 開啟下載的 `explore.html`。如果沒有開始下載，請到[版本頁](https://github.com/WildPig2077/physical-ai26-course-project/releases/tag/showcase-20261230)的 **Assets** 點選 `explore.html`。

頁面約 6.7 MB，影片、照片與逐題資料都在同一份檔案裡。只有點開證據或報告連結才需要網路與組內存取權限。若瀏覽器限制附件下載或校方限制執行本機 HTML，可直接查閱 [54 組移盒實測](../../README.md#收納盒位置實驗)與[兩種倒向的全部 48 題](directions.md)。已有專案副本時，也可從 `docs/showcase/` 開啟相同的 `explore.html`。

## 三分鐘看懂兩個任務

| 頁籤 | 試試看 | 核對的實驗 |
|---|---|---|
| 成果總覽 | 兩段影片可一起播放，也可以各自暫停或拖曳。 | [逐幀來源與倍速](media/SOURCE.md)。Entry 用獨立展示片段，Advanced 為直立保留集第 0 回合。 |
| 抓取線索 | 按「移除位置」，比較相同起點下的六個時刻。 | [12 組配對](../entry-level/blockil/paired12.csv)。相機仍運作，只將積木位置和衍生特徵歸零。 |
| 移動收納盒 | 固定排列 A，切換 X+3、X+6。三顆都進盒，末段移動量卻很不同。 | [54 個實際起點](../entry-level/blockil/box54.csv)。兩張末幀無法獨自證明穩定，請看最後 30 步的最大位移。 |
| 扶正屋頂 | 點選 9324-56 與「換個倒向」。選擇畫面下的步數查看不同時間。 | [48 題對照](../advanced-level/house-side-transfer.md)與 [371 幀 G4 前視影像](media/strips/SOURCE.md)。取樣間隔不等，沒有補幀。影像若早於判分，請以物理紀錄為準。 |
| 版本比較 | 用 55 筆模型選 G4，在「原判定」與「放妥並撤手」間切換。再選第 9322-58 題，切換兩份權重。 | [55 筆](../advanced-level/house-grasp-review.md)和 [7 筆](../advanced-level/house-seven-recheck.md)都通過該題，但只有前者用到指墊平移。兩份模型、四個版本、開發題和新題各自計分。 |

試題格可用方向鍵移動。兩張影像對照採各自的實驗時間。成功率、接觸力與線速來自實測記錄，讀取或切換本頁不會啟動模擬器。另有 [8 題失敗和 2 題短暫接觸的原尺寸圖](media/transfer/SOURCE.md)。

## 從倉庫證據重新建立

課程 §6.4 要求整理實驗結果與討論。互動頁為本組補充說明，正式報告另見[單份英文 PDF](../report/report.pdf)。本頁引用原始評測結果，沒有替換評測器。僅需 Git 中的資料，即可在根目錄重建 HTML。

```sh
python -B -m unittest discover -s tests -p "test_showcase*.py"
python -B -m scripts.showcase.dashboard --out outputs/advanced/showcase-preview.html
python -B -m scripts.showcase.dashboard --check
```

- 第一行使用 Python 標準庫，核對數據、圖片對應、播放時間、模板和頁面載入限制。第二、三行用另裝的 Pillow 與 PyAV。生成時使用 CPython 3.11、Pillow 11.3.0（libwebp 1.5.0）、PyAV 15.1.0（libx264）。其他編碼庫版本可能產生不同位元組。`--check` 比對本機重建與已提交的 HTML，不覆寫檔案。
- [資料載入](../../scripts/showcase/results.py)核對權重、配對、倒向、診斷與逐題欄位。[頁面產生器](../../scripts/showcase/dashboard.py)會檢查四版分數、開爪位置變化、影像雜湊與時間戳，並將[排版](../../scripts/showcase/layout.html)、[樣式](../../scripts/showcase/style.css)、[互動程式](../../scripts/showcase/interact.js)與資料合併。若要修改，請編輯來源再重建。
- [影片轉檔](../../scripts/showcase/clips.py)將兩段 WebP 轉為可拖曳的無聲 H.264，每段 251 幀，尾幀停留 1 秒。54 張末幀由 JPEG 轉為 WebP，保留 1280 × 480 像素。轉碼有損，頁面不以重壓縮後的影像重新量測距離或顏色。
- 從最初模擬紀錄重新擷取圖像另需原始存檔。這些封包不隨 Git 提供。可查閱[雙動畫](media/SOURCE.md)、[診斷圖](media/transfer/SOURCE.md)、[逐步圖](media/strips/SOURCE.md)的重建說明與對照表。
