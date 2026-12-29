# 積木倒著開始，能維持到手臂接觸嗎？

[驗收數據，27 場](evidence/fallen-starts.csv) · [三角端面起步，另 24 場](house-xy-yaw-reset.md) · [扶正與評分方式](house-assembly-xy-yaw.md#9-扶正與強化學習)

**能。** 紅頂可側臥在兩個斜面中的任一面，綠橋可側躺或翻面，兩件也能同時躺著。若只讓屋脊抵桌，紅頂可能先自己倒向一側。本組因此先採三角端面朝下的紅頂做扶正，並把斜面朝下、橋側躺及兩件同倒留作另外的初態。課程 §2.2 允許自訂任務，沒有要求倒放的方向或這些門檻。

![第 10 家族，腕部相機第 5 步實際影像。綠橋與紅頂同時側倒。](evidence/both-fallen.png)

## 先讓手臂不動

2026-12-29 本機 Isaac Sim 5.1.0 實測。固定第 00、05、10 三個[開發家族](house-xy-yaw-reset.md)的中心和 D 組水平角，各跑 9 種條件。原位張爪 5 步後再保持 120 步，合計 27 × 125 = 3,375 個物理步。每秒 60 步，第 5、125 步各留兩台相機的 RGB，共 108 張。每格列的是場景數，兩件同倒只算一場。

| 初始支撐面 | 場數 | 手臂靜止時的實測結果 |
|---|---:|---|
| 兩件直立 | 3 | 都維持直立，作為對照 |
| 紅頂的左或右斜面 | 6 | 都維持指定斜面朝下，傾角約 135° |
| 綠橋任一側面或平頂 | 9 | 都維持側躺或平頂朝下 |
| 紅頂斜面、綠橋側面同時朝下 | 6 | 三個家族、兩個方向都維持倒姿 |
| 紅頂屋脊朝下 | 3 | 第 5 步接近 180°，第 38、39、38 步偏離起始目標超過 10°，第 125 步約 135° |

前四列中 21 場含穩定倒放，另有 3 場直立對照。**54 件物件在第 6～125 步均有桌面支撐，屋脊朝下的三場仍然翻倒。** 因此接桌次數無法單獨判斷姿態是否保持。這 27 場測得手碰物、手碰桌與兩物互碰的峰值合力均為零。偏離 10° 只用於標記何時開始明顯改變，不是成屋判定。

## 三角端面朝下的試驗有何不同？

這批 27 場的斜面起步和[先前的三角端面起步](house-xy-yaw-reset.md)使用不同支撐面。後者讓紅頂繞自身長軸轉 ±90°，綠橋直立，再搭配 12 組中心與水平角。兩個方向各 12 場都有連續 120 步桌面支撐。機械手臂若要扶正，還必須辨認屋脊朝哪邊、避開橋、施力並撤手。兩批自由沉降都沒有嘗試抓放，不能拿來算扶正率。

## 如何重現

[姿態產生器](../../scripts/diagnostics/house_fallen_pose.py)使用資產座標系，左右由物件局部軸定義。旋轉後以碰撞頂點最低點放到桌面上方 1 µm，保留環境預設的碰撞、材質、重量和重力。1 µm 是防止浮點重設穿入的初值，不是夾持補償。原始角度及位移單位分別為度、毫米。

從專案根目錄使用已設定好的 Isaac Sim 環境及全新輸出目錄。下例為 Windows。本批只讀開發配置，無需示範或學生權重。[稽核程式](../../scripts/diagnostics/house_fallen_audit.py)會核對來源、目標位姿、逐步資料和每張影像，再從紀錄重建 CSV。

```powershell
python -B -m pytest -q tests/test_house_fallen_pose.py
python -B scripts/diagnostics/house_fallen_start.py --headless --enable_cameras --device cuda:0 --out-dir outputs/advanced/fallen "--kit_args=--/app/vulkan=false --d3d12 --/renderer/multiGpu/enabled=false"
python -B scripts/diagnostics/house_fallen_audit.py outputs/advanced/fallen --csv outputs/advanced/fallen/verified.csv
```

原始摘要 SHA-256 為 `a6e90b72428bb56fb714d2d02ecf885eac016459138f1ddd35e8d3d9df47248b`。本組整理的 CSV 為 `732f71e291a2794ad1e0e7519a0344f52dfaed80b4def705ac4e177285b293a7`。重跑時需保存各自的摘要及原始輸出。
