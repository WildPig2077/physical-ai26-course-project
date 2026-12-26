# 積木座標與雙相機投影實測

[回到蒐集規格](../ground-truth-collection.md) · [固定轉換與資產 SHA-256](object-frames.json) · [Issue #35](https://github.com/WildPig2077/physical-ai26-course-project/issues/35)

**三顆積木換位、轉向後，局部座標仍跟著各自的幾何。** 兩組擺位、兩台相機、三顆積木，共 12 組完整入鏡的網格投影與實例遮罩完全重合。這項本機診斷使用模擬器給定的位姿，尚未驗收正式 Recorder、抓取標籤或學生的視覺定位能力。

## 同步畫面

紅 X、綠 Y、藍 Z，白點為幾何原點。每支箭頭長 56 mm，投影後會縮短或重疊。兩組分別重設，各取步 126、模擬時間 2.100 s、兩台相機各自第 64 幀。下圖為相機 RGB 裁切放大，點圖可查看細節。

| 本組擺位 | 前視 | 腕部 |
|---|---|---|
| A　官方初始方向 | [![A 前視](table-front.png)](table-front.png) | [![A 腕部](table-wrist.png)](table-wrist.png) |
| B　換位並轉向 | [![B 前視](yaw-front.png)](yaw-front.png) | [![B 腕部](yaw-wrist.png)](yaw-wrist.png) |

**判讀綠橋。** +X 沿厚度，+Y 朝凹口，+Z 沿跨度向上。在局部 Z = 0 截面沿 X 穿過 Y = −10 mm，網格交點位於 X ≈ ±19.277 mm。改為 Y = +10 mm 沒有交點。這項檢查可區分凹口與橋背。單看投影重合無法判斷軸名和正負方向。

**判讀圓柱。** 初始 +Z 朝上，落穩後兩組的 +Z 均與環境鉛直相差約 5.66°。此角度取物件 +Z 與環境 +Z 兩單位向量內積的反餘弦。保留滾動後的姿態，圓柱的無向長軸另用於視覺誤差計算。

## 設定與核對方法

[官方場景](../../../packages/simulator/src/simulator/tasks/toy_blocks_collection/toy_blocks_collection_env_cfg.py#L60-L105)提供初始 Root。[相機模板](../../../packages/simulator/src/simulator/tasks/template/single_arm_franka_cfg.py#L72-L116)提供雙視角。保留官方 Root、公開入盒判定及位置泛化範圍。B 的額外旋轉僅供檢查座標附著。

- 本機 Windows、Isaac Sim 5.1.0、專案 `97743cc`，使用[八段綠橋](../bridge-collision.md)任務 `HCIS-ToyBlocksCollection-BridgeCompound-SingleArm-v0`。單環境、seed 17，固定顏色與燈光，強度 5000、色溫 5600 K。沒有啟用教師或 Recorder。
- 依綠、藍、紅順序，A 的初始 Root XY（m）為 (3.227, 0.902)、(3.414, 0.751)、(3.518, 0.852)。B 為 (3.260, 0.915)、(3.433, 0.762)、(3.512, 0.863)，另繞環境 +Z 轉 +28°、−31°、+38°。三顆初始 Root 高度均為 0.45 m。
- 控制 60 Hz、兩相機各 30 Hz。保持開爪，步 44 到 68 將 J6、J7 目標從預設值線性增加 15°、12°，其後保持。步後讀 RGB、實例 ID、光軸深度和當下相機位姿。以 ID 對場景路徑辨識積木，光學軸依序向右、下、前。
- 從可見網格納入一次尺度。以齊次直行向量計算 `p_C = inverse(T_E_C) · T_E_R · T_R_O · p_O`。用拍攝時內參 K 投影正深度點，像素中心採 (u + 0.5, v + 0.5)。以三角面最前交點對照深度，不能直接用幾何原點的深度代表表面。

## 重跑四張疊圖與十二組量測

從包含本頁及兩支診斷腳本的儲存庫根目錄執行。先選擇重算原始檔或重新擷取，再跑同一支量測腳本。輸出目錄須為新路徑，避免覆寫舊證據。以下只檢查步 126 的四個視角，其他步的負對照另列。

### 選擇輸入

**重算原始檔。** 原始場景版本 `97743cc`。登入有倉庫讀取權限的 GitHub 帳號，下載 [gt35-step126-97743cc.zip](https://github.com/WildPig2077/physical-ai26-course-project/releases/download/gt35-projection-97743cc/gt35-step126-97743cc.zip)。交接包含四組原始 PNG、NPZ、實例對照 JSON，以及兩組逐步紀錄與去除本機路徑的 manifest。原始資料放在[預發行附件](https://github.com/WildPig2077/physical-ai26-course-project/releases/tag/gt35-projection-97743cc)，重算腳本請用本 PR 的版本。將 ZIP 放在儲存庫根目錄，先核對 SHA-256，再解壓到本機。

```text
978615662de8b51a267513e6ba82b4a6049fe75b9b2ea244944f1618d547acd7
```

```bash
python -m zipfile -e gt35-step126-97743cc.zip outputs/entry-level/gt35-reference
```

**重新擷取。** 沒有交接包也可以從頭跑。使用[模擬器環境](../../getting_started.md)，確認載入本分支的 simulator、Isaac Lab、LeIsaac 和 Isaac Sim 5.1.0，且可讀取官方 Franka 資產。下列是本組 Windows 單 GPU 實測參數。Linux 依安裝環境省略整個 `--kit_args` 參數。

```bash
python scripts/diagnostics/capture_block_projection.py --headless --device cuda:0 --out outputs/entry-level/gt35-run/raw "--kit_args=--/app/vulkan=false --d3d12 --/renderer/multiGpu/enabled=false"
```

[擷取腳本](../../../scripts/diagnostics/capture_block_projection.py) 開啟相機，兩台均設 `update_latest_camera_pose=True`、`data_types=["rgb", "distance_to_image_plane", "instance_id_segmentation_fast"]`、`colorize_instance_id_segmentation=False`。成功時印出 `Completed 4 views`。核對 `raw/` 下 `{table,yaw}-126-{front,wrist}` 四組各有下列三個檔案，不能只看程序結束碼。

| 檔案 | 用來核對的內容 |
|---|---|
| PNG | 640 × 480 原始 RGB |
| NPZ | `K`（px）、`pose`（相機光學座標系）、`obj`（綠、藍、紅及盒子 Root），位姿為 XYZ（m）與 wxyz。`z` 為光軸深度（m），`mask` 為原始實例 ID，另有 `step`、`frame`。新擷取另存 `stamp`（模擬 s），原始包從同擺位逐步 JSON 查時間 |
| JSON | 本次擷取的實例 ID 與場景路徑對照。每次重跑都按路徑辨識積木，不沿用前次整數 ID |

### 離線計算

使用獨立 Python 3.11 環境。本機驗過 NumPy 1.26.0、SciPy 1.15.3、OpenCV 4.11.0、Pillow 11.3.0、usd-core 26.11。下列套件僅供離線診斷，避免在模擬器環境另外安裝 USD。若使用新擷取，把 `--raw` 改為 `outputs/entry-level/gt35-run/raw`，並指定不同的輸出目錄。

```bash
python -m pip install numpy==1.26.0 scipy==1.15.3 opencv-python-headless==4.11.0.86 Pillow==11.3.0 usd-core==26.11
python scripts/diagnostics/check_block_projection.py --raw outputs/entry-level/gt35-reference/raw --out outputs/entry-level/gt35-reference/check
```

[量測腳本](../../../scripts/diagnostics/check_block_projection.py) 核對資產雜湊後，輸出四張同名疊圖及 `metrics.json`。逐一比對下表的 `rgb_centroid_px`、`valid_depth`、`depth_p95_um`，另查每顆的 `iou` 和每組的 `delta_mm`。本腳本針對三顆完整入鏡、可由固定色相分離的校準畫面，不處理一般遮擋。

**本機複驗。** 原始包解壓重算的四張疊圖與本頁 PNG 逐位元相同。另用 Isaac Sim 重新擷取，四個視角均為第 64 幀。按物件路徑對應後，12 組遮罩逐像素相同，IoU 皆為 1.000，有效點數及深度 P95 一致。兩次 RGB 形心誤差之差取絕對值，12 組最大為 0.016 px（四捨五入）。不同字型與重新渲染可能改變圖檔，以上數字不作正式驗收門檻。

## 量測結果與限制

每格依序為**綠、藍、紅**。下列數字來自上圖對應的原始 640 × 480 影格，僅描述本次結果，正式容差另由小批資料校準。

| 擺位與相機 | RGB 與實例遮罩形心距離（px） | 有效深度點數 | 深度絕對誤差 P95（µm） |
|---|---|---|---|
| A 前視 | 0.215 / 0.057 / 0.119 | 761 / 495 / 407 | 1.026 / 0.687 / 1.205 |
| A 腕部 | 0.097 / 0.187 / 0.097 | 1735 / 2064 / 1769 | 0.090 / 0.143 / 0.622 |
| B 前視 | 0.049 / 0.037 / 0.044 | 767 / 523 / 416 | 0.973 / 0.702 / 0.480 |
| B 腕部 | 0.056 / 0.122 / 0.022 | 1880 / 2021 / 1702 | 0.717 / 0.237 / 0.496 |

- **輪廓與深度。** 投影與實例遮罩的交集像素數除以聯集像素數，12 組 IoU 均為 1.000。將交集內縮一像素，僅保留深度為有限正值的點，比較可見面與 `distance_to_image_plane`（m）。深度和網格來自同一模擬場景，不能推論實體相機精度。
- **RGB 核對。** 固定光色下取 OpenCV HSV 的 S、V 均大於 60。綠、藍、紅的 H 分別取 44–77、102–139、0–7 或 170–179。各取最大連通區，計算與實例遮罩形心的歐氏距離。
- **雙視角位置。** 給定網格和真值方向，分別從兩台相機的實例遮罩形心、表面深度中位數迭代配準平移。兩個原點估計轉回環境後的歐氏距離（mm），A 為 0.083 / 0.696 / 0.036，B 為 0.068 / 0.030 / 0.050。
- **負對照。** A 步 42 綠橋在腕部畫外，步 52 僅見 350 像素。錯用步 42 腕部外參投影到步 126，藍、紅形心分別偏離 117.96、119.44 px，綠橋被判在畫外。A 步 6 綠橋前視 IoU 為 0.982，完整入鏡的結果不可外推到重設初期。
- **交接。** 左右指按感測器名稱讀取。兩次重設的第 2 步，雙指參考點間距與手指關節位置和相差約 0.396 mm，留待錄製端查核。依 [#17](https://github.com/WildPig2077/physical-ai26-course-project/issues/17) 另驗步前影像對時。原版場景、跨環境與續錄、閉爪接觸、抬升滑落、成本和移除標籤後的重播仍待驗收。
