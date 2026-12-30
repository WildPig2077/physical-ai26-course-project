# 側倒扶正的 10 題診斷圖

[新擺位實驗](../../../advanced-level/house-side-transfer.md)先固定了 [48 題](../../../advanced-level/evidence/side-transfer-inputs.csv)，A 與 G4 都通過其中相同的 40 題。以下挑出 G4 全部 8 個失敗回合，以及通過但指尖曾碰橋的 2 個回合。每張起始圖都取自暖機後、第一次命令前的前視相機。

| 觀察結果 | 初始畫面 | 補充畫面與判讀 |
|---|---|---|
| 規劃未通過 | [9324-67](9324-67-step0000.jpg)、[9325-56](9325-56-step0000.jpg) | 夾爪及紅頂相對橋的預估淨空均小於 5 mm，未起推。 |
| 接近後未起推 | [9324-72](9324-72-step0000.jpg)、[9324-73](9324-73-step0000.jpg)、[9325-60](9325-60-step0000.jpg)、[9325-66](9325-66-step0000.jpg) | 啟推檢查的四個物理步中，手掌軸誤差曾超過 2 mm。9324-73 的指面誤差也超過 2.5 mm。 |
| 推後仍側倒 | [9324-68](9324-68-step0000.jpg) | [第 440 步](9324-68-step0440.jpg)扶正檢查時，紅頂仍傾斜約 90°。 |
| 有支撐但超出對齊範圍 | [9324-56](9324-56-step0000.jpg) | [第 1,200 步](9324-56-step1200.jpg)為終局。最後 30 步沿橋方向偏差約 −16.318 mm，超出 ±15 mm。 |
| 通過，右指曾碰橋 | [9324-65](9324-65-step0000.jpg) | [第 662 步](9324-65-step0662.jpg)拍在接觸結束後 20 步。接觸在第 640–642 步，峰值 0.587 N。 |
| 通過，左指曾碰橋 | [9325-68](9325-68-step0000.jpg) | [第 662 步](9325-68-step0662.jpg)拍在接觸結束後 13 步。接觸在第 643–649 步，峰值 0.710 N。 |

模擬每秒 60 步，前視相機每秒更新 30 次，封包只保存部分影像。**第 662 步是接觸後的第一張存檔畫面**。接觸時間及力值取自物理紀錄。判讀依據見[逐題結果](../../../advanced-level/evidence/transfer55-a-g4-9324-9325.csv)、[診斷數據](../../../advanced-level/evidence/transfer55-diagnostics.csv)及[批次雜湊](../../../advanced-level/evidence/transfer55-a-g4-9324-9325-summary.json)。

## 影像與重建方式

[對照表](mapping.csv)保留拍攝步數、相機幀號、原始 PNG、輸出 JPEG、各自解碼 RGB 與軌跡的 SHA-256。14 張圖都保留 640 × 480 全畫幅。JPEG 採品質 92、4:4:4 有損壓縮，與原始像素有差異。各張 RGB 平均絕對誤差的最大值為 0.929，像素值範圍為 0–255。

[匯出腳本](../../../../scripts/showcase/export_transfer.py)需要原始 G4 封包。這些私有大檔不隨 Git 提供。將範例中的 `archives/g4` 換成含 `xt24`、`xt25` 的存檔目錄，保留兩批的 `trial.json`、`summary.json` 和各回合目錄。從專案根目錄執行，選擇未使用的輸出目錄。

```sh
python scripts/showcase/export_transfer.py --runs archives/g4 --docs docs/advanced-level/evidence --out outputs/showcase/transfer
```

原建置環境使用 Python 3.11、NumPy 1.26.0、Pillow 11.3.0 及 libjpeg-turbo 3.1.1。不同編碼器可能產生不同的 JPEG 檔案雜湊。將換行統一為 LF 後，`mapping.csv` 的 SHA-256 為 `97a1c864d56f64550c6d656fafbf337647f6b1d96427823ae8e9aca057e7e836`。

[返回兩段前視實測](../SOURCE.md)
