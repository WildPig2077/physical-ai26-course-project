# 積木任務｜RMPflow 移動避牆與無途經點抓放實測

**保留原版牆面與關節硬限位。** 在指定的往返測試中，提供後牆幾何後，Franka 以不同的關節組合到達手掌目標，未量到接觸。三顆抓放只完整成功一次，現階段不採用為大量錄製的預設控制器。

本組自主實驗，關聯 [#19](https://github.com/WildPig2077/physical-ai26-course-project/issues/19) 和 [#17](https://github.com/WildPig2077/physical-ai26-course-project/issues/17)。[官方錄製](../../packages/simulator/src/simulator/tasks/toy_blocks_collection/toy_blocks_collection_env_cfg.py)與[公開評測](../../eval/toy_blocks_collection_eval.py)的初始 J2 均為 −45°。本實驗保留這些檔案。移動避牆無法消除重設瞬間的穿透，首幀、工作空間和錄製回讀差異仍待驗證。

後續 [V3 指尖與收納盒接觸診斷](rmpflow-box-contact.md) 使用八段綠橋與另一套控制器，附五組開爪後的測試起點。兩次實驗分開統計。

## 重跑方法

使用專案模擬環境，在根目錄執行[獨立診斷程式](../../scripts/diagnostics/toy_blocks_rmpflow.py)。每次指定未使用的輸出目錄。實測基底 `8d35ebf`，Isaac Lab `4df6560`，Windows、Isaac Sim 5.1.0、GPU PhysX、單環境、60 Hz。Windows 本機另帶 `--kit_args="--/app/vulkan=false --d3d12 --/renderer/multiGpu/enabled=false"`。不需要相機、Recorder 或模型權重。

```bash
python scripts/diagnostics/toy_blocks_rmpflow.py --headless --device cuda:0 --mode forward --blind --output outputs/rmp/blind
python scripts/diagnostics/toy_blocks_rmpflow.py --headless --device cuda:0 --mode forward --output outputs/rmp/wall
python scripts/diagnostics/toy_blocks_rmpflow.py --headless --device cuda:0 --mode pick --order 102 --seed 17 --output outputs/rmp/pick17
```

- `--mode reverse` 對調起點和終點。`--blind` 只對 RMPflow 隱藏牆，PhysX 始終啟用原牆。`--position-only` 把七軸速度目標設成零。預設將 RMPflow 的角度和速度目標一併送到驅動器，每步讀回核對。額外速度目標超出[官方七軸位置加夾爪的動作介面](../../packages/simulator/src/simulator/tasks/template/single_arm_franka_cfg.py)，不得當作現有策略的正式 Rollout 成績。
- `result.json` 提供每輪摘要。`trace.npz` 的首維為物理步，包含階段、手掌目標、剛體與物體姿態、實際關節、兩組驅動目標、各剛體淨接觸力和逐步入盒判定。姿態順序為世界座標 XYZ（m）與四元數 wxyz，手臂單位為 rad、rad/s，接觸力單位 N。重設時穿透修正的瞬間反力不可換算成真機負載。
- [內建 RMPflow](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/manipulators/concepts/rmpflow.html) 用碰撞球近似手臂。本組用三個靜態長方體表示後牆、面板、下框，工作區表面 Y 分別為 150、155、160 mm。模型只適用目前機座和場景。積木、桌子和盒子有物理碰撞，未加入避障器。未驗證任意障礙物。

## 1　同一起點與手掌目標，規劃器能否避牆？

採錄製場景，seed 17。本組指定起始七軸 (−17, −35, 0, −135, 0, 90, 45)°。僅用 J1 改成 +17° 的參考姿態讀取手掌目標位置、方向。執行中不要求到達該組關節角度。反向對調兩姿態。沒有中間目標。先前固定 J2 直接轉 J1 的對照，兩端靜止時無接觸，移動時有 21/210 步接觸。

| 本組控制方式 | 方向 | 隱藏牆面時接觸步／總步 | 提供牆面時接觸步／總步 | 提供牆面後最終位置／角度誤差 | 持續到位起始秒 |
|---|---|---:|---:|---:|---:|
| 位置 | 正 | 1400/1500 | 0/1500 | 0.212 mm／0.123° | 19.17 |
| 位置 | 反 | 1431/1500 | 0/1500 | 0.186 mm／0.102° | 18.83 |
| 位置與速度 | 正 | 463/480 | 0/480 | 0.300 mm／0.072° | 5.30 |
| 位置與速度 | 反 | 470/480 | 0/480 | 0.463 mm／0.107° | 5.35 |

接觸步為任一機械臂剛體淨接觸力非零的步數，每步最多計一次。此組接觸都出現在第三連桿。持續到位指位置誤差 ≤5 mm、旋轉誤差 ≤3°，直到結束至少 30 步。檢查 `settled` 時還須核對 `contact_steps`，到位仍可能碰牆。以上為本組門檻，物理步取樣未保證步間無碰撞。PR 入口追加重跑正向位置與速度兩組，分別重現 463 步及 0 步接觸。

## 2　只給抓取及放手目標，能否完成三顆入盒？

使用公開場景和原版積木。腳本讀取模擬器真值，依各物件網格中心、朝向及盒子位置設定每顆兩個手掌目標。腳本決定順序與夾爪開閉，RMPflow 每步用實際關節狀態產生動作。沒有懸停、抬升、搬運或撤回途經點。未使用視覺辨識、學習模型或官方 State Machine。

- [官方判定](../../eval/toy_blocks_collection_eval.py)要求 60 秒內三顆根節點同時位於盒座標 X (−142.5, 133.2)、Y (−95.9, 93.2)、Z (0, 110) mm 的開區間。診斷關閉自動重設，每步呼叫原判定，總長不超過 3600 步。最後一秒持續在盒內另列為本組檢查。
- 開始先維持原目標 35 步，再啟用 RMPflow。抓取及搬運各段等到位置誤差 <5 mm 且方向誤差 <4° 持續 12 步，或滿 475 步即進入下一動作。開閉爪各 28 步，最終再觀察 65 步。初測 012 採 10 步、300 步上限及另一組放手偏移。這些皆為可調實驗參數，不能只歸因於順序。
- 盒子水平位移為末步與第 35 步根節點 XY 差的長度。下表的「留在盒內」按最後 60 步逐顆核對。0、1、2 依序代表綠、藍、紅。

| 批次 | 順序 | seed | 模擬秒數 | 留在盒內 | 盒子水平位移 mm |
|---|---|---:|---:|---|---:|
| 初測 | 012 | 17 | 31.98 | 藍紅 | 40.3 |
| 調整 | 210 | 17 | 47.68 | 藍紅 | 78.4 |
| 調整 | 102 | 17 | 45.03 | **藍綠紅** | 78.2 |
| 重跑 | 102 | 17 | 44.90 | 藍紅 | 75.5 |
| 新排列 | 102 | 31 | 44.18 | 藍紅 | 76.7 |
| 新排列 | 102 | 73 | 44.25 | 藍紅 | 81.9 |
| PR 入口追加驗證 | 102 | 17 | 44.90 | 藍紅 | 66.7 |

前六輪共成功 1 次，追加驗證也未成功，無中止回合。這些是探索性結果，不能估計泛化成功率。相同 seed 的重設與接觸狀態仍有微小差異。七輪在重設後前 35 步各有 30 步第三連桿接觸，之後未量到第三連桿接觸。

成功回合在第 2615 步（43.58 秒）首次通過，持續 88 步。最後一秒已放手，三顆根節點距各自最終位置均小於 0.3 mm。但三段搬運均達步數上限才開爪，盒子也移動了 78.2 mm。其餘回合綠色橋形積木曾被推開、搬運中滑落或未越過盒緣就放手。優先檢查閉爪前對準、持物越過盒緣和放手條件。
