# 偏心與偏航能重現 9403-19 的承重逾時嗎？

[主動抓放與固定命令重播](house-speed-followup.md) · [物理模擬程式](../../scripts/diagnostics/house_offcenter_stack.py) · [CPU 回讀](../../scripts/diagnostics/house_offcenter_audit.py)

在這組無相機、水平零速落下對照中，**沒有重現原先紅頂線速反覆跨越 15 mm/s 的現象**。這是針對一個已知開發失敗的物理診斷。原題仍判逾時，120 Hz 僅用來檢查步長敏感度。

## 固定起步

從 9403-19 最後 30 個物理步的 USD 根姿態還原幾何中心及長軸。世界 XY 取算術平均，軸角採 180° 週期圓平均。綠橋名義中心固定在 (3.27862834, 0.78760152) m，方向 139.19364°。紅頂相對綠橋可選對中或偏心 (−5.50072, +1.03956) mm，對正或偏航 −3.65243°。這裡的符號採紅頂角減綠橋角。

紅頂底面離橋頂 3 mm，兩件都水平、初速為零。機械手臂在原位張爪。每個頻率各在兩次獨立程序中依下表順序與相反順序重複，每次重設沿用同一家族種子 833807956。每個條件持續兩秒，以最後半秒的 30 或 60 個物理步比較。

| [逐次紀錄](evidence/house-offcenter.csv) | 60 Hz 正序 | 60 Hz 反序 | 120 Hz 正序 | 120 Hz 反序 |
|---|---:|---:|---:|---:|
| 對中、對正 | 5.46 | 5.24 | 2.63 | 2.80 |
| 只偏航 | 4.53 | 4.20 | 1.07 | 2.98 |
| 只偏心 | 11.45 | 11.89 | 8.26 | 8.86 |
| 偏心且偏航 | 6.17 | 6.52 | 8.58 | 8.45 |

表中為紅頂回報質心線速峰值，單位 mm/s。原回合末窗的奇、偶步均速為 15.619、6.092 mm/s，29 對相鄰步均跨越門檻。16 次被動落下均未跨越，奇偶均速差最大為 1.807 mm/s。60 Hz 有 240/240 步、120 Hz 有 480/480 步持續承重且手指均未接觸，屋頂對橋及橋對桌的垂直支撐力中位數約 0.981 和 1.962 N。

同一質心的相鄰位置距離除以步長，60 與 120 Hz 的最大值為 2.584 和 1.313 mm/s，窗內任兩個取樣點最大距離為 0.04446 和 0.01095 mm。位置差分只量到取樣端點間的位移，不能替代瞬時速度判分。

**限制**　60 Hz 首個取樣時綠橋已偏離名義中心約 1.11 mm。偏心且偏航時，60 Hz 的末窗平均 Y 偏移約 −0.08 至 −0.06 mm，120 Hz 約 +1.04 mm。名義值相同仍會落在不同接觸位置。這組對照沒有包含抓放時的殘餘速度、傾斜及接觸過程，不能據此斷定原逾時由某一項或解算器造成。正反序重複也不代表新家族。

## 重現

從專案根目錄執行。模擬需要原 Isaac Sim 5.1 環境，無須權重或相機。Windows 的原測試在 RTX 5070 Ti Laptop GPU 上額外使用 `"--kit_args=--/app/vulkan=false --d3d12 --/renderer/multiGpu/enabled=false"`。以下 Bash 使用新輸出目錄。

```bash
out=outputs/advanced/offcenter-reproduction
for order in forward reverse
do
  flags=()
  if [ "$order" = reverse ]; then flags=(--reverse); fi
  for hz in 60 120
  do
    python -B -m scripts.diagnostics.house_offcenter_stack --headless --device cuda:0 \
      --hz "$hz" --out-dir "$out/$hz-$order" "${flags[@]}" || exit 1
  done
done
python -B -m scripts.diagnostics.house_offcenter_audit --root "$out" --out "$out/offcenter.csv"
```

公開程式含固定幾何常數。若另有原始 9403-19 的 `ep019.npz`，在稽核命令加上 `--reference-trace` 和該檔路徑即可核對 SHA-256、原回合相對姿態及奇偶線速。原始軌跡另存。
