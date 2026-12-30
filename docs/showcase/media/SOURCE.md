# 首頁兩段實測影像的來源

兩段都取自 Isaac Sim 的前視相機，固定裁切成 448 × 336。每段保留 251 張相機畫面，以約 30 fps 播放 8.333 秒，再停留最後一張 1 秒。動畫沒有補幀。兩段採用不同倍速，不能以畫面進度比較任務耗時。

| 動畫與靜態圖 | 實測來源 | 擷取範圍與倍速 |
|---|---|---|
| [積木入盒](entry.webp) · [封面](entry-cover.png) | [BlockIL v1](../../../scripts/blockil/README.md) 展示，seed 9182，回合 0。這次展示獨立於 [50 個公開設定擺位](../../entry-level/blockil/public50.csv)。 | `dual-camera.mp4` 左側前視，0 起算第 21–1521 幀，模擬時間 0.350–25.350 秒，**3 倍速**。封面用第 939 幀。 |
| [直立堆疊](advanced.webp) · [封面](advanced-cover.png) | [VisualIL v4 直立保留集](../../advanced-level/house-heldout-v4.md) 的[第 0 回合](../../advanced-level/evidence/heldout-v4-episodes.csv)，55 筆示範，固定方向。批次種子 20261229，`held_in_dist_right_00` 的種子為 2048710330。 | `ep000_rgb.npz` 的 `front_0020` 至 `front_0370`，模擬時間 0.633–12.300 秒，**1.4 倍速**。封面用 `front_0219`。 |

入盒影片每秒記錄 60 次動作前觀測，相機每秒更新 30 次。最後一幀在第 1,522 次動作前，達標由該步動作後的評測紀錄確認。直立堆疊的最後一幀在第 738 步，軌跡顯示最後 30 步均有支撐。側倒扶正另見[新擺位診斷圖](transfer/SOURCE.md)。

## 核對與重建

[逐幀對照](frames.csv)列出來源編號、模擬時間、播放時間及壓縮前裁切 RGB 的 SHA-256。[檔案清單](sources.json)記錄原始檔、建置腳本、逐幀表及成品雜湊。裁切座標從左上角起算，右下界不含在內。PNG 封面保留裁切後像素，循環 WebP 採有損壓縮。

[重建腳本](../../../scripts/showcase/build.py)使用已錄製的原始檔。這些私有大檔不隨 Git 提供。[組內訓練資料及權重](../../project-resources.md)可供重跑實驗，重跑結果另有自己的錄影與雜湊。若已有原始存檔，將下列範例中的目錄換成各自位置。

- `archives/entry` 需有 `dual-camera.mp4` 和 `video-check.json`。
- `archives/upright` 需有完整 30 回合的 `summary.json`、`ep000.npz` 和 `ep000_rgb.npz`。

從專案根目錄執行，輸出選未使用的目錄。原建置環境使用 Python 3.11、NumPy 1.26.0、PyAV 15.1.0、Pillow 11.3.0 及 libwebp 1.5.0。

```sh
python scripts/showcase/build.py --entry archives/entry --heldout archives/upright --out outputs/showcase
```

核對時將腳本與 CSV 的換行統一為 LF。不同解碼器或編碼器版本可能影響像素或檔案雜湊。
