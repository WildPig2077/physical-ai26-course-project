# Issue #3 ｜ 橋形積木的碰撞模型是否符合可見形狀？

**結論**　官方單一凸包封住了凹槽。換成八段凸包後，探針可以穿過開口，球和短棒能落入槽內，夾具對準空處也量不到反力。相同質量下，八段模型的重心和慣性更接近均勻密度的視覺網格。這些判斷都能在沒有機器手臂和 State Machine 的情況下重現。

**適用範圍**　八段模型通過這批凹槽與靜態支撐檢查。動態碰撞仍受接觸偵測距離和時間步長影響，偏心夾持的重心下移量與轉角也未收斂。這些結果不足以證明真實物件的抓取表現。

![凹槽剖面、球心高度與夾具反力](figures/bridge-contact.png)

## 如何選用

| 用途 | 任務 ID | 綠塊資產 |
|---|---|---|
| 官方錄製基準，公開評測沿用原始資產 | `HCIS-ToyBlocksCollection-SingleArm-v0` | [Bridge.usd](../../packages/simulator/assets/scenes/living_room/objects/Bridge/Bridge.usd) |
| 本組自主實驗，需明確選用 | `HCIS-ToyBlocksCollection-BridgeCompound-SingleArm-v0` | [BridgeCompound.usda](../../packages/simulator/assets/scenes/living_room/objects/Bridge/BridgeCompound.usda) |

[小組任務](../../packages/simulator/src/simulator/tasks/toy_blocks_collection/bridge_compound_env_cfg.py)只替換綠色橋形積木的資產路徑。用新 ID 執行錄製時沿用相同的抓取邏輯。切回原 ID 即可回復。兩版資料分目錄保存，分開回報。請勿把小組資產覆蓋到原檔或改動 [公開評測](../../eval/toy_blocks_collection_eval.py)。

八段資產引用原檔，將原可見網格上的碰撞停用，讓一個連續的橋身與七段橋拱共用一個剛體。離線圖以可見封閉網格體積為分母。執行時的接觸位置另由球形探針量測。

![橋形積木中央剖面](figures/bridge-section.svg)

先前的 Isaac Sim 碰撞視圖可供辨識資產外形（[官方](https://github.com/WildPig2077/physical-ai26-course-project/blob/468a459e680437f2019138d9de510da2f3ea44bd/docs/entry-level/bridge-official.png)、[八段](https://github.com/WildPig2077/physical-ai26-course-project/blob/468a459e680437f2019138d9de510da2f3ea44bd/docs/entry-level/bridge-compound.png)）。以下統計只取本次的獨立實驗。

## 比較基準

- **官方資產與模板**　直接讀取 `Bridge.usd`、`Cylinder.usd`、`Triangle.usd`、`storage_box.usd`。四份原檔與分支基準 `8d35ebf` 的 SHA-256 一致。每件質量依錄製與評測設為 0.100 kg。依[任務設定](../../packages/simulator/src/simulator/tasks/toy_blocks_collection/toy_blocks_collection_env_cfg.py)及[共用模板](../../packages/simulator/src/simulator/tasks/template/single_arm_franka_cfg.py)採用 60 Hz、反彈速度閾值 0.01 m/s、摩擦關聯距離 0.00625 m。額外跑 120、240 Hz 比較。
- **小組候選模型與控制項**　本組沿用 `468a459` 的碰撞設計，`BridgeCompound.usda` 使用八個凸包。程式逐三角形確認兩版可見網格相同。四件物件與夾具的形狀材質由 PhysX 讀回，靜、動摩擦係數都為 0.5，恢復係數為 0。均勻密度是幾何參考假設，沒有量測實物。
- **獨立實驗**　本機 Isaac Sim 5.1.0、Isaac Lab `4df6560`、RTX 5070 Ti Laptop、CUDA、D3D12。只載入資產和測試治具。沒有載入任務腳本、機械臂、IK、State Machine、策略或入盒評分。球、棒、參考方塊和夾具為合成治具，使用 0.2 mm 接觸偏移與 0 mm 靜止偏移。測試平板和夾具不代表原版桌面或 Franka 指尖。
- **配對方式**　同一批次各測試相隔 2 m，兩模型採相同局部姿態和負載。60 Hz 另交換兩模型的世界位置再跑。測試刻意覆蓋不同條件，行數不能當成獨立隨機樣本或成功率。下表採 `x60`，另標頻率者除外。

## 1　接觸位置與質量分布

用半徑 1.5 mm 的球以 30 mm/s 接近。參考值由球沿直線掃過可見網格的三角面、邊與頂點求出，計入球半徑。量測值取速度向量偏離初值超過 1 mm/s 的第一個取樣點。以球前緣自初始球心走過的距離表示，越短代表越早接觸。60 Hz 每步前進 0.5 mm，微小差值僅作記錄。

| 檢查 | 視覺幾何參考 | 官方單一凸包 | 八段凸包 |
|---|---:|---:|---:|
| 正對槽中心，首次接觸 | 25.958 mm | 6.723 mm | 25.957 mm |
| 從側面穿越開口，40 mm/s | 應能穿過 | 6.723 mm 受阻 | 球心通過約 56 mm，無接觸 |
| 重心距離誤差 | 0 mm | 2.658 mm | 0.004 mm |
| 慣性張量相對誤差 | 0% | 11.075% | 0.023% |

橋形各測 13 條路徑。12 條應碰到表面的路徑中，八段最大絕對差在 60、120、240 Hz 分別為 0.213、0.072、0.031 mm。另一條是刻意穿過空隙。官方在 7 條凹槽正向路徑提早約 10.90 至 19.24 mm，背面和橋腳沒有同樣問題。重心與慣性用封閉網格的有向四面體積分，和 PhysX 動態剛體比較，慣性相對差採 Frobenius 範數。

藍色圓柱與紅色三角柱各測兩面，收納盒測四側內壁和底面。這九條路徑在主對照批次的取樣差均小於 0.01 mm。四件物件在各自選定的平放姿態下，靜止後可見最低點與平面差小於 0.02 mm。這是抽查，未涵蓋所有邊角和姿態。

## 2　支撐與動態接觸

橋形積木固定，凹槽朝上。10 g 的球和短棒從外框中心上方 27 mm 釋放。短棒尺寸 8 × 26 × 8 mm。相反方向另做平頂支撐對照。

| 測試 | 官方單一凸包 | 八段凸包 | 判讀 |
|---|---:|---:|---|
| 半徑 5 mm 小球的靜止球心高度 | 24.277 mm | 5.135 mm | 視覺網格預測 5.140 mm |
| 短棒的靜止中心高度 | 23.276 mm | 4.954 mm | 官方把棒架在槽口 |
| 翻面後在平頂放 20 mm 方塊 | 29.277 mm | 29.277 mm | 置中均穩定 |
| 同一方塊往側面偏 26 mm | 翻落 | 翻落 | 重心投影超出支撐面 |
| 收納盒底部放 20 mm 方塊 | 兩版共用盒子 | 中心高 14.286 mm | 內底面高 4.286 mm |

### 為什麼初測有小球掉出去？

初測把場景重力設為零，再於質心施加等效重量。同批八段動態剛體的自動接觸偵測距離（contact offset）在 60 Hz 為 0.56 至 0.74 mm。最終實驗恢復場景重力 9.81 m/s²。為單獨測試此參數，先讀回預設值，再只覆寫八段碰撞體的接觸偵測距離。這個距離影響何時建立接觸，和物件靜止表面的位置不同。

| 內建重力，初始球心高度 6、10、15、20、25、27 mm | 最終結果 |
|---|---|
| 60 Hz，自動值 5.45 mm | 六個高度皆停在槽內，交換位置後相同 |
| 60 Hz，固定 0.2 mm | 15、25、27 mm 的球穿入模型後掉出，另三個停在槽內 |
| 120 Hz，自動值 1.3625 mm 或固定 0.2 mm | 兩組各六個高度皆停在槽內 |
| 240 Hz，自動值約 0.34 至 0.74 mm | 六個高度皆停在槽內 |

表中數值取自固定橋形支架的 PhysX 讀值（`fixed_min_mm`、`fixed_max_mm`），與同批動態八段剛體一致。平板對照的球最終都停在 5 mm。另以質心施加等效重量，兩種施力方式的最終分類一致。即使最終停穩，過程仍有暫時穿入，例如 60 Hz 自動值從 20 mm 釋放時，球心最低到 3.65 mm。自動值隨頻率變化，不能將跨頻率差異全歸因於步長。固定 0.2 mm 是測試條件，沒有寫回資產。

## 3　摩擦

標準方塊、兩版橋形、直立圓柱及平放三角柱各測 10°、20°、25°、26°、27°、30°、35°。沿坡觀察 0.4 秒，從 0.1 秒後的速度斜率估計加速度。庫侖滑動參考為 `a = g(sin θ − μ cos θ)`，理想臨界角 `atan(0.5) = 26.565°`。最大轉角小於 1°、沿坡加速度大於 0.03 m/s² 才列出滑動摩擦估計。

- 八段模型在 26° 和 27° 分別移動 1.03 與 8.52 mm，30° 實測 0.654 m/s²，理論 0.657 m/s²。低角度有些微漂移，沒有精確量到靜摩擦臨界值。
- 主對照各批的標準方塊與兩版橋形在 27°、30°、35° 的反推動摩擦係數約 0.500。直立圓柱在 25° 已翻倒，三角柱在 26° 轉動約 9°。這些運動無法用純平移公式驗證其動摩擦係數。

## 4　獨立夾持

兩片 6 × 8 mm 接觸面沿滑軌對夾，各自離物件 6 mm。以指定速度接近，之後以指定法向力夾緊。在 0.40 至 0.55 秒量兩側軸向反力，再對物件質心施加 0.981 N 向下力，觀察 0.85 秒。夾具不會跟隨物件或依接觸調整目標。主條件為每側 2 N、40 mm/s、偏航 0°。

- **參考方塊**　理想對稱夾持門檻為每側 `mg/(2μ) = 0.981 N`。0.95 N 時掉落，1.00 N 時下滑 3.39 mm，1.10 N 時下滑 0.022 mm。門檻只適用於對稱、無偏心力矩的條件。
- **夾空處**　沿開口方向偏 10 mm，高度置中。官方每側量到約 2 N，夾距約 38.55 mm。八段每側為 0 N，夾距到達治具下限約 22.55 mm。兩版夾實心橋身都能建立約 2 N。此處只比較加載前反力，避免物件掉落碰到其他部位。
- **偏心夾持**　沿背面偏 9 mm，八段重心在 60 Hz 下移 4.63 mm，互換世界位置後為 5.49 mm。120、240 Hz 分別為 2.22、0.47 mm。相對開始加載時的姿態，60、120、240 Hz 最後分別轉動 26.82°、13.88°、3.43°。以加載前兩夾具中心的中點作為積木剛體上的參考點，重心下移量減去該點下移量即為兩點相對高度的改變。60 Hz 主對照的 4.63 mm 中約 2.86 mm 來自旋轉，其餘 1.77 mm 是參考點下移，無法直接換算成接觸面的滑動距離。每側提高至 3 N，60 Hz 下移約 0.14 mm。另測上下橋腳、幾何中心、20 與 80 mm/s、偏航 ±5°。下橋腳的案例兩版均掉落。這些測試沒有推導真實指尖所需夾力。

## 重跑與判讀

驗證基準為 `8d35ebf`。本次輸出的六批逐步姿態、速度、反力均與前次獨立測試逐值相同。原版 `Bridge.usd` 的 SHA-256 為 `a653965d24402e6b7a4f895f342c48459274e7c95a1f5396325f7fa6e6b0648b`，八段 `BridgeCompound.usda` 為 `447d11636898424911f081eab36ae7f12844ebc5ca6679cf2e6983a7adfc2c2e`。

在專案根目錄執行。離線測試需要 Python、NumPy、SciPy、usd-core 和 pytest。只有要從原檔重建時才執行 `python scripts/datagen/build_bridge_collision.py`，該指令會覆寫候選資產。

```bash
python -m pytest -q tests/test_bridge_collision.py
```

接觸測試使用[模擬器環境](../getting_started.md)，需 NVIDIA GPU。每批寫入新目錄，重跑時另選輸出路徑。下列命令在 Bash 執行，切換到已啟用 Isaac Lab 的環境後即可使用。

```bash
set -e
out=outputs/bridge-validation
rig=scripts/diagnostics/bridge_contact.py
python "$rig" "$out/x60"
python "$rig" "$out/y60" --swap
python "$rig" "$out/x120" --hz 120
python "$rig" "$out/x240" --hz 240
python "$rig" "$out/n60" --narrow
python "$rig" "$out/n120" --hz 120 --narrow
python scripts/diagnostics/measure_bridge_contact.py --csv "$out/measurements.csv" "$out"/{x60,y60,x120,x240,n60,n120}
```

- [獨立場景](../../scripts/diagnostics/bridge_contact.py)的 `x60` 為主對照，`y60` 互換位置。其餘 `x` 批次調整頻率，`n` 批次另將八段碰撞體的 contact offset 固定為 0.2 mm。夾具接近命令相同，接觸後由力控制，實際行程可不同。腳本不會寫回 USD。
- 每批 136 項，合計 816 筆。每批須有 `trace.npz` 和 `ALL_DONE`。原始逐步軌跡、`parameters.npz` 物理參數、`meshes.npz` 可見網格及 `scene.json` 雜湊與試驗條件存於輸出目錄。最終版在暖機後恢復小球釋放高度，分析時讀取第零幀核對。
- [量測工具](../../scripts/diagnostics/measure_bridge_contact.py)輸出 CSV。正的 `early_mm` 表示提早接觸，穿越空隙用 `hit` 判讀。夾持時 `L_N`、`R_N` 是加載前每側反力，`drop_mm` 為重心下移，包含脫落後自由落體距離，`turn_deg` 為加載後到最後一幀的相對轉角。
- [工程驗收 A](engineering-alignment.md)仍需分開查核實際手指接觸、整臂搬運與三件物件在盒內相互堆疊。這次不推估抓取、滑落或入盒成功率。
