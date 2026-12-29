# 轉得少，為什麼反而放不上去？

[雙旋轉開發結果](house-xy-yaw-d-seeds.md) · [252 份命令重建](evidence/xy-yaw-branch-check.csv) · [本機補測](evidence/xy-yaw-branch-rerun.csv) · [可達性與對稱文獻](house-manipulation-literature.md)

同一條積木長軸有相差 180° 的兩個等價朝向。在已知失敗的開發題 9320-47，較短的轉向使第七軸超出關節限制。保留原規劃器，原先拒絕才另試等價角，可以在這一題完成抓放。

![原規劃的第七軸角度最高 169.18 度，超過 166 度上限。換到另一個等價轉向後可在原限制內執行。](evidence/j7-chart.png)

圖中是封存真值輸入下的目標角。上限為 2.8973 rad，原計畫第 552～697 列合計 146 列超出，執行前即遭拒絕。替代計畫的屋頂轉向多走約 7.45°，手腕卻有足夠角度餘量。兩者的放置朝向相差恰好 180°，符合原任務的長軸對齊要求。

## 先回讀既有起步

課程 §2.2 要求實作並驗證原創任務。以下[候選轉角和選擇次序](../../scripts/diagnostics/house_yaw_fallback.py)由本組設計，只重選固定軌跡的手腕方向。其他六個關節及夾爪命令保持不變，未列舉所有七軸逆運動學解。

從 9317 的 48 題及 9318、9319、9320 各 12 題 D 起步，重建真值、前視 RGB 原版與可見輪廓版的 252 份命令，與封存檔逐位元相同。原先通過檢查的 250 份命令與診斷維持原樣。通過命令檢查仍可能在物理執行時失敗。

[另兩份拒絕與同題 RGB 對照](evidence/xy-yaw-branch-check.csv)都使用原始起步。把抓取及放置角分別化到 [−90°, 90°)，各加上 −360°、−180°、0°、180°、360° 之一。扣掉已拒絕的原角度組合，真值與輪廓版各重查 24 組，分別只有一組通過 775 步的關節角、命令速率、位置、朝向及名義淨空檢查。前 316 列不變，後續僅第七軸改變。轉角由 −86.27°、−85° 改為 +93.73°、+95°。若有多組可行，依序取搬運轉角絕對值較小、起始角絕對值較小和關節餘量較大者。全程不讀成敗標籤。

## 另跑三回合

本機使用 Isaac Sim 5.1、RTX 5070 Ti Laptop GPU 和 D3D12。三回合各開新程序，固定五步預備、60 Hz、1,200 步上限與原連續 30 步判定。預備後的物理狀態指紋相同，三張前視首圖各有不同。兩種影像方法只用當次前視首圖、校正及自身關節做規劃。

| [本機補測](evidence/xy-yaw-branch-rerun.csv) | 本機原規劃 | 實際採用轉角 | 達標步 | 紅頂承重中位數 |
|---|---:|---:|---:|---:|
| 真值 | −86.27° 拒絕 | +93.73° | 738 | 0.981 N |
| 前視 RGB 原版 | +89.94° 通過 | +89.94° | 738 | 0.981 N |
| 前視 RGB 輪廓版 | −84.875° 拒絕 | +95.125° | 738 | 0.981 N |

本機首圖和雲端封存首圖不同，所以視覺推算的轉角會略變。各自用本機同一張首圖離線核對新舊計畫，再執行可行的計畫。三次實測的七軸最小限位餘量依表序為 26.82°、27.00°、26.98°。取所有物理步與七軸的 $|\dot q_j| / v_{j,\max}$ 最大值，分別為 34.4%、33.5%、34.9%。速率參考沿用[原程式](../../scripts/diagnostics/house_yaw_commands.py)的前四軸 2.175 rad/s、後三軸 2.61 rad/s。這些是實測，圖中比較的是命令。

三回合都在第 273 步抬起，雙指同時接觸紅頂共 420 步，第 641 步最後觸指，第 646 步實測張爪達標，第 738 步完成（12.30 秒）。最後 30 步皆有屋頂與橋面、橋與桌面承重且無手指接觸。末窗紅頂線速峰值依序 6.16、3.88、7.65 mm/s，指定後牆通道未量到力。此次只補測一個已知失敗的開發家族，未改原始統計，也無法估計其他家族的改善率。

## 重現

先準備原 v4 權重、Isaac Sim 和專案環境。以下從儲存庫根目錄執行，`$out` 請用新路徑。Windows 本機額外傳入 `"--kit_args=--/app/vulkan=false --d3d12 --/renderer/multiGpu/enabled=false"`。

```bash
model=outputs/advanced/improve/vision/v4
out=outputs/advanced/d-fallback-reproduction
python -B -m pytest -q tests/test_house_yaw_commands.py tests/test_house_yaw_fallback.py
for mode in gt rgb contour
do
  python -B -m scripts.diagnostics.house_yaw_fallback_rollout \
    --mode "$mode" --model-dir "$model" --out-dir "$out/$mode" \
    --headless --enable_cameras --device cuda:0 || exit 1
done
python -B -m scripts.diagnostics.house_yaw_fallback_audit \
  --root "$out" --model-dir "$model" --out "$out/local.csv"
```

若持有原始封存的三個 48 題批次和九個新種子批次，另可指定其共同父目錄 `$archive`，重建 252 份命令。公開摘要未附權重、影像或逐步軌跡。單元測試使用合成資料。

```bash
python -B -m scripts.diagnostics.house_yaw_fallback_replay \
  --root "$archive" --model-dir "$model" --out "$out/cpu252.csv"
```
