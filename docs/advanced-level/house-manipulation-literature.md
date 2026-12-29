# 紅頂小房子｜如何分辨追蹤、滑移、放置與視覺問題

[任務設計](house-assembly-xy-yaw.md) · [側倒扶正](house-righting.md) · [放手高度對照](house-xy-yaw-release.md) · [開發實測](house-xy-yaw-rollouts.md)

**先找出失敗發生在哪一步。** 新擺位有 7 題在手指接觸以前就停了，應先查關節追蹤。已接觸卻翻不動時要分開看桌面滑移、指尖滑移和翻轉力矩。放上後逾時，則需把質心瞬時速度和同一測點的位移分開檢查。這三件事可以在現有控制器上驗證，暫緩引入 RL。見[八題側倒失敗的控制對照與接觸紀錄](house-side-recovery.md)。

課程《Robot Learning from Evaluation Feedback》§2.2、§6.4 要求設計任務並用資料驗證改進。以下採[本組任務設計](house-assembly-xy-yaw.md)與 `packages/simulator/src/simulator/tasks/house_assembly/success.py` 的既有判定。文獻查核至 2026-12-29。本文與[速度及接觸重播](house-speed-followup.md)合計查閱 13 篇研究全文、1 篇摘要與 11 份 NVIDIA 技術文件。下列實測和對照設計屬本組，未使用正式保留集。

| 觀察到的問題 | 文獻提供的檢查方法 | 本組測到什麼 |
|---|---|---|
| 手指還沒碰到紅頂就撤回 | [隱式驅動](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup/ext_isaacsim_robot_setup_gain_tuner.html#understanding-joint-drives)要看角度、速度和目標的變化 | [原等待時間內小幅修正 J1、J3](house-gate-tracking.md)，新擺位多完成 2 題，仍有 2 題對準超時 |
| 推到了，積木只滑不翻 | [Correa 等](https://goldberg.berkeley.edu/pubs/2019-CASE-correa-Robust-Toppling.pdf#page=3)分開檢查指尖、桌面滑移與翻轉力矩 | [加高 3 mm](house-righting.md)在同批 24 題比原高度多完成 12 題，新擺位未全數重現 |
| 屋頂落在橋上卻逾時 | [PhysX 解算說明](https://nvidia-omniverse.github.io/PhysX/physx/5.6.1/docs/RigidBodyDynamics.html#solver-iterations)區分跨步回報速度和位移差分 | [固定命令重播](house-speed-followup.md)重現兩步往返，改變物理步長也改變了放置路徑 |
| 換了角度，第七軸超限 | [IKLink](https://arxiv.org/pdf/2402.16154#page=4)檢查全程關節解能否銜接 | [測試不同等價角](house-yaw-fallback.md)，兩份被拒計畫都找到替代解，來自同一擺位 |
| 動作要不要改成 RL | [殘差強化學習](https://arxiv.org/pdf/2407.16677#page=2)保留基線，只學修正 | [開發集結果](house-xy-yaw-d-seeds.md)支持保留原前視策略。先確認影像能觀察到需修正的誤差，再決定是否訓練 |

## 1　側倒扶正時，找出先滑動的接觸面

**本組開發實測。** [端面著地的扶正紀錄](house-righting.md)中，同一批 24 題原位張爪 440 步，自行扶正 0/24。一次比較中，原指高完成 8/24，提高 2 mm 完成 17/24，另有 3 次安全拒絕、4 次接觸後回倒。同機提高 3 mm 和 4 mm 都扶正了能出手的 21 題，兩組各完成 20/24，逾時題不同。3 mm 多留約 1 mm 的垂直重疊，故選作複測條件。合看原高度與加高 2 mm 的五組重跑，120 次中 15 次拒絕，實推 105 次，58 次成功、47 次失敗。47 次失敗都有主指接觸力和桌面承重。在接近平衡角前，分別取各回合最大值再取組內中位數，失敗與成功的近桌底邊沿推向位移為 25.29 與 2.94 mm，偏航為 7.79° 與 1.70°。五組共用 24 題，這些差距用於找原因，不設為新門檻。

**力學初篩。** Correa 等在 [Robust Toppling for Vacuum Suction Grasping，CASE 2019，§III–IV、圖 2–3](https://goldberg.berkeley.edu/pubs/2019-CASE-correa-Robust-Toppling.pdf#page=3)（[DOI](https://doi.org/10.1109/COASE.2019.8843273)）將指尖滑動、桌面能否抵抗平移與偏航、繞目標邊的力矩分開檢查。模型假設已知多面體與質心、準靜態單點推動。Franka 指墊可能多點接觸，應先查實際受力位置。

參考 Hyland 等 [Before the Tipping Point: Force-Guided Active Perception for Shape-Agnostic Estimation of 3D Centers of Mass，2026 預印本，§III.B–G、圖 1](https://arxiv.org/abs/2609.12894)，將起動問題簡化成水平桌面、水平力垂直目標邊、無偏航、指尖不滑、緩慢加力。令 $b$ 為質心投影至目標邊的垂距，$h$ 為實際推力作用線離桌高度，$\mu_s$ 為屋頂與桌面有效靜摩擦係數。比較 $F_{tip}=mg b/h$ 與 $F_{slide}=\mu_s mg$。當 $b/h < \mu_s$，模型預測先起翻。質心從剛體讀回，包圍盒中心不能代用。作者以未越過臨界角的推拉動作估參，沒有驗證本組翻正率。

| 本組可調指高增量（mm） | 名義高度（約 mm） | 距 35.39 mm 頂面的名義高差（mm） | 假設實際高度等於名義高度，臨界力較原高降低 $1-29/h$ |
|---:|---:|---:|---:|
| 0 | 29 | 6.39 | 0% |
| +2 | 31 | 4.39 | 6.45% |
| +3 | 32 | 3.39 | 9.38% |
| +4 | 33 | 2.39 | 12.12% |

**試驗順序。** 高度表是試算。高差縮小時，指墊圓角、追蹤誤差與碰撞外形都可能改變接觸面。

1. **固定速度曲線，只換高度。** 從首個主指接觸步對齊，記錄接觸點高度、法向、作用點沿邊偏移、指墊相對屋頂的切向速度、目標邊兩端相對桌面的位移、繞邊轉角與偏航。分開記未碰到、擦過頂面、指尖滑、底邊滑、轉到別面及安全拒絕。檢查滑移先於起翻或發生在落地後。單看整段最大位移無法區分兩者。
2. **固定高度，再各改一項。** 先把水平推向對準三角端面上與目標底面相接的長邊法向，使作用線盡量通過質心投影。再比較同路徑、同行程的原時序與減低初觸速度後平順加速的時序。另測繞目標邊的短圓弧，觀察接觸能否持續到質心投影越邊。Hyland 等 [Multi-Modal Non-Prehensile Estimation of Physical Parameters via Press-and-Pull Tipping，2026 預印本，§2.1–2.3、圖 1–2](https://arxiv.org/pdf/2609.33138#page=4)以高摩擦球形指尖、腕力回授和向下壓力穩住近側支點。這裡只借用圓弧和滑移檢查。下壓也可能增加阻力矩，不能直接移植其力值。
3. **若底邊持續滑動，才考慮第二支點。** Shirai 等 [Robust Pivoting Manipulation using Contact Implicit Bilevel Optimization，IEEE T-RO 2024，§III、圖 2–3](https://merl.com/publications/docs/TR2024-096.pdf#page=3)（[DOI](https://doi.org/10.1109/TRO.2024.3422053)）研究兩個外部滑動接觸如何維持。原場景只有桌面，先查同一夾爪的另一指能否在不碰桌、不卡住轉動時限位。若須加擋塊，另立治具實驗，不借綠橋或後牆充當支點。

統計仍以每組全部 24 題為分母，列出逐題改善與退步、拒絕、碰桌、橋移動，以及扶正後重新定位並成屋的數量。僅翻過臨界角仍須等放穩、撤爪與原判定全部通過。

### 有些屋頂根本沒被推到

[新擺位的 24 次嘗試](evidence/roof-righting.csv)中，8 次沒有出手。第 68 題手與綠橋太靠近。其餘 7 題在等候時，指高、垂直速度等條件符合，但手掌水平誤差未連續 4 步達標。水平誤差取掌心在推向和橫向兩個局部軸上相對目標的 $\max(|e_x|,|e_y|)$，每一步都要 ≤2 mm。

| 題號 | J1、J3 首次改往目標移動的步序 | 第 189、190、191、192 步的水平誤差（mm） |
|---|---|---|
| 56 | 181、180 | 3.131、2.873、2.599、2.312 |
| 66 | 179、179 | 2.192、1.965、1.728、1.482 |
| 67 | 182、182 | 3.308、3.099、2.872、2.628 |
| 70 | 181、180 | 2.237、2.050、1.853、1.647 |
| 71 | 183、182 | 2.738、2.580、2.407、2.222 |
| 76 | 183、183 | 4.522、4.290、4.032、3.751 |
| 77 | 184、183 | 4.323、4.117、3.886、3.633 |

原始批次 `bnew31`、`bnew32` 的每題 `trace.npz` 含步 0。將 `action[k-1]` 對齊 `joint_pos[k]`、`joint_vel[k]`，掌心讀 `measured_finger_mm[k,2:4]`。第 174～192 步，兩軸的角度命令各自不變，目標角一直大於實測角，但一開始兩軸都在減小。14 個軸次各換向一次，末速仍為正的 11.78～19.33 mrad/s。第 66、70 題進入容許範圍後分別只剩 3、2 個合格取樣。這支持接近段的反向餘速消耗了等待時間，尚無證據顯示關節持續卡住。

[本組控制器](../../scripts/diagnostics/house_righting/controller.py)在此段直接用角度和角速度修正 J2、J4，J1、J3 仍有[底層隱式關節驅動](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup/ext_isaacsim_robot_setup_gain_tuner.html#understanding-joint-drives)。[關節摩擦說明](https://docs.omniverse.nvidia.com/kit/docs/omni_physics/107.3/dev_guide/rigid_bodies_articulations/articulations.html#articulation-joint-friction)與[驅動穩定性指引](https://docs.omniverse.nvidia.com/kit/docs/omni_physics/107.3/dev_guide/guides/articulation_stability_guide.html#drive-stability)指出，停下與否還受衝量、阻尼和步長影響。現有軌跡不足以分離各因素。若比較限幅修正，應保留原等待上限和安全條件，另量通過時及首觸時的水平速度、滑移與成屋。原檢查只限制垂直速度，通過時可能仍在水平移動。

Singhose 等的 [Time-Optimal Negative Input Shapers，ASME 1997，摘要](https://doi.org/10.1115/1.2801233)討論反向脈衝縮短反應時間的代價，包括額外振動與致動負荷。該文研究輸入整形，沒有替本組的有限時間回授選定幅度或時序。

**本組後續對照。** [限幅修正 J1 和 J3](house-gate-tracking.md)保持原等待上限、起推門檻及 +3 mm 高度。兩批配對各多完成五題和兩題。新擺位的兩個新增成功都能逐步核對到第 174 步。修正後較快對準，但通過時手掌的水平速度也提高，不能由位置合格推論已靜止。

## 2　已承重且手已離開，為何線速仍超標？

**本組開發實測。** [直立抓放的 144 回合](house-xy-yaw-rollouts.md)中，10 次放置後逾時。末 30 步各案紅頂線速峰值為 15.24～25.77 mm/s，以六個頂點各自在相鄰兩步的位移除以步長，所得峰值為 1.74～6.40 mm/s。前者是模擬器輸出，後者是由位姿重建的區間平均速度大小，兩者都不足以單獨認定實際抖動幅度。**維持 60 Hz、1,200 步、兩件線速各嚴格小於 15 mm/s，其他條件同時連續達標 30 步。** 不平滑、不改用差分評分，10 次均保留逾時。

**接續驗證。** [第 9403-19 題的固定命令重播](house-speed-followup.md)在 60 Hz 重現末段隔步超速。此時每個物理步都有四個正法向力接觸點，受力中心相鄰步平均移動 3.534 mm，隔兩步只有 0.004 mm。改成 120 Hz，仍在 60 Hz 節拍送出原命令，末段未超速，但物件在抓放途中已走出不同軌跡。[只加入偏心或偏航的被動對照](house-offcenter.md)也沒有重現。這些資料支持先查接觸歷史和步長敏感性。

### 本組對照｜不經夾持，放置後還會逾時嗎？

**這 24 次被動落下都沒重現超速。** 取種子 9317 的 12 個 D 組橋位，將紅頂與綠橋按名義中心和方向對齊，紅頂底面高出橋面 3 mm。兩物起始速度設零，手臂留在原位張爪，關閉相機。各跑 2 秒，物理和固定命令同步採用 60 或 120 Hz。每組比較最後 0.5 秒，120 Hz 只供診斷。

| [12 對被動堆疊](evidence/house-passive-stack.csv) | 60 Hz | 120 Hz |
|---|---:|---:|
| 末窗有兩層支撐、手已離開且當步幾何與速度合格 | 360/360 步 | 720/720 步 |
| 紅頂質心線速峰值的跨題中位數（mm/s） | 3.853 | 1.764 |
| 紅頂質心線速最大值（mm/s） | 9.059 | 2.639 |
| 同一質心相鄰兩步直線距離除以步長的最大值（mm/s） | 1.213 | 0.841 |
| 末窗內紅頂質心任兩次取樣的最大距離（mm） | 0.0203 | 0.0072 |

12 對的瞬時速度峰值都隨步長縮短而下降。即使使用同一質心，瞬時速度與整步位移估計仍有差距。第 1 步量得的屋頂相對橋面平面偏差在 60 Hz 為 1.254～1.361 mm，在 120 Hz 為 0.0002～0.340 mm。兩者的第 1 步經過不同秒數，也沒有第 0 步的實測姿態。這組資料反映了整段物理步長變化，無法隔離最後半秒的解算誤差。

[原任務 10 次逾時](evidence/house-passive-timeouts.csv)在末 30 步各有 4～30 步紅頂線速超標，拿掉這一條做診斷時，其他條件每例皆維持 30 步。原任務末步偏心 0.954～7.058 mm，橋的方向與對應 D 組最多差 88.09°，舊檔未保存逐步質心位置。被動落下與實際放手的角度、偏心和接觸歷史不相同，無法據此歸咎於放手、認定 PhysX 有錯或調寬判定。

<details>
<summary>如何重跑與核對</summary>

在專案根目錄使用已安裝模擬套件的 Isaac Sim 5.1 環境。兩次實測請分開啟動，使用全新輸出目錄。[執行程式](../../scripts/diagnostics/house_passive_stack.py)會存每一步的質心狀態、關節、接觸及判定量。[CPU 回讀程式](../../scripts/diagnostics/house_passive_stack_audit.py)另核對擺位、固定張爪、步長、判分程式與軌跡雜湊。

```bash
python -B -m scripts.diagnostics.house_passive_stack --hz 60 --out-dir passive/pass60 --headless --device cuda:0
python -B -m scripts.diagnostics.house_passive_stack --hz 120 --out-dir passive/pass120 --headless --device cuda:0
python -B -m scripts.diagnostics.house_passive_stack_audit --passive-dir passive --out-dir out/passive
python -B -m pytest -q tests/test_house_passive_stack_audit.py
```

若要同時產生原任務逾時表，回讀時加上 `--yaw-dir data --model-dir model`，另指定全新的輸出目錄。`data` 下需有原始 `yawgt48`、`yawrgb48`、`yawedge48` 三批完整軌跡和影像，`model` 需有凍結的 v4 權重。僅有 CSV 可複核表內統計。實測資料包獨立保存。

</details>

### 怎麼進一步區分動態放手與解算差異？

1. **先查測點與時鐘。** [Isaac Lab 2.3.2 的 RigidObjectData](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab/isaaclab.assets.html#isaaclab.assets.RigidObjectData.root_state_w) 在 `root_state_w` 分別記錄剛體原點位姿與質心速度。先查評分器實讀欄位，再取同一物理步更新後的 `root_com_state_w`。逐軸比對質心速度與相鄰質心位移除以步長。對頂點 $P$，用 $v_P=v_C+\omega\times(p_P-p_C)$ 換算至同一世界座標測點，再與該頂點位移對照。保留前後一步、方向反轉、角速度與整窗淨漂移。15 mm/s 等速行進一個 60 Hz 步長僅 0.25 mm，瞬時值和區間平均可以不同。
2. **看接觸點與衝量。** 同步存紅頂對綠橋、橋對桌、紅頂對桌、兩指對兩物的接觸點數、座標、法向、間距與衝量。用 [Isaac Sim 5.1 的 RigidPrim](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/py/source/extensions/isaacsim.core.prims/docs/index.html#isaacsim.core.prims.RigidPrim.get_contact_force_data) 時，先設過濾對象及足夠容量。`get_contact_force_data()` 的預設 `dt=1` 回傳量應按衝量解讀，傳入實際物理步長才換算為平均力。切向資料另查 `get_friction_data()`，其錨點不能逐列當成法向接觸點。查超標步是否伴隨支撐點跳換、穿入後分離或支撐交替，缺測不能填零。
3. **分開查放手與被動堆疊。** 從共同起步完整重播成功及逾時案例，另在獨立診斷場景讓手臂遠離，對照紅頂單放桌面、橋單放桌面及相同朝向的兩件堆疊。若只有抓放後出現持續位移與轉動，優先查放手瞬間的相對速度、落差及撤爪擦碰。若被動堆疊也有反覆速度換向、低淨漂移及接觸點跳換，優先查碰撞外形和解算敏感度。這些現象只能縮小原因範圍。
4. **每次只改一項，另列物理診斷。** 先看 [Isaac Sim 5.1 的接觸偏移、靜止偏移與材質合成](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/simulation_fundamentals.html#contact-and-rest-offset)，再依 [Omni Physics 107.3 的碰撞指引](https://docs.omniverse.nvidia.com/kit/docs/omni_physics/107.3/dev_guide/guides/collision_guide.html)查接觸緩衝區警告，獨立增加位置迭代次數。若要對照完整抓放，再測 120 Hz 物理，保持 60 Hz 動作及相同秒數，檢視每個子步和原 0.5 秒窗。這些變體都不併入原成績。[同版已知限制表](https://docs.omniverse.nvidia.com/kit/docs/omni_physics/107.3/dev_guide/guides/current_limitations.html)明示接觸中途的 USD 快照無法完整還原內部歷史，也不宜依靠 Solver Residual Reporting 調參。

**研究依據與適用範圍。** Le Lidec 等 [Contact Models in Robotics: A Comparative Analysis，IEEE T-RO 2024，§IV.B、圖 15](https://simple-robotics.github.io/publications/contact-models/static/paper/lelidec2024contacts.pdf#page=14)（[DOI](https://doi.org/10.1109/TRO.2024.3434208)）以平面拖動方塊比較不同步長下的軌跡與能量一致性，未直接測此處的 PhysX 堆疊。Zhou 等 [When the Simulator Fails, Not the Policy: Auditing Contact Artifacts in Simulated Robot Benchmarks，2026 預印本，§3.2–3.5、§4.4](https://arxiv.org/html/2610.41857v1#S3)（[PDF](https://arxiv.org/pdf/2610.41857)）採逐步記錄、從頭重播與單因子複測。其偵測條件包括速度大於 0.5 m/s，針對高速彈飛。不能將該文在 RoboTwin 特定 PhysX 版本定位的錯誤套到本例。

## 3　前視遮擋與 180° 等價

- **先測交界歸屬。** Stoiber 等 [SRT3D: A Sparse Region-Based 3D Object Tracking Approach for the Real World，IJCV 2022，§4.4、§5.1](https://arxiv.org/pdf/2110.12715#page=13)（[DOI](https://doi.org/10.1007/s11263-022-01579-8)）用已知模型渲染深度與物件標記，丟棄被遮擋的輪廓對應。原法已有追蹤初值。本組可由同一張 RGB 的紅、綠候選姿態聯合投影，按預測前後關係保留前景輪廓、略過被遮住的後景，並排除拱門內緣。不得讀模擬器真值遮罩或深度。
- **把任務對稱和單張影像多解分開。** Meden 等 [BOP-Distrib: Revisiting 6D Pose Estimation Benchmarks for Better Evaluation under Visual Ambiguities，WACV 2026，圖 1、§3](https://arxiv.org/pdf/2408.17297)（[DOI](https://doi.org/10.1109/WACV61042.2026.00159)）顯示視角與遮擋會改變可區分的姿態。直立長軸沿用 180° 週期角差，179° 與 1° 差 2°。遮擋造成的其他角度候選保留分數差，不能因此視作等價。側倒另辨著地面及朝上軸。

先在完全相同的首圖上核對 02-A、02-C、00-D，再以相同起步重跑全部家族。[原 12 個家族](house-xy-yaw-rollouts.md)合併 A 到 D 時，輪廓版 45/48 高於原版 43/48。只看雙旋轉時卻是 10/12 對 11/12。[增至 48 個 D 家族](house-xy-yaw-d-seeds.md)後，輪廓版 43/48，原版 47/48。應分別回讀抓空、放置逾時和規劃拒絕。

**物件方向等價，手腕的運動限制仍不同。** 第 9320-47 題揭露了[目前的選角限制](../../scripts/diagnostics/house_yaw_commands.py)。抓取與放置先依端點選定一對角度，之後只能讓兩端一起加減半圈，無法改變搬運時的相對轉角。[獨立補測](house-yaw-fallback.md)在第一個候選違反限制時比對其他等價抓放方向的整段關節角與角速度。兩個原本被拒的輸入都找到一組替代方案，本機重新取得影像後也能放穩。

Costanzo 等在 [Motion Planning and Reactive Control Algorithms for Object Manipulation in Uncertain Conditions，Robotics 2018，§3.2–3.3、圖 14 與 §5](https://www.mdpi.com/2218-6581/7/4/76)用理貨任務說明對稱物件的等價對齊仍要考慮工作空間、碰桌及關節限制。Wang 等的 [IKLink，ICRA 2024，演算法 1 與 §V.E](https://arxiv.org/pdf/2402.16154#page=4)以時間間隔和關節速限判斷相鄰解能否銜接。本組只借用逐步檢查可行性的原則，固定 v4 下 5 × 5 組手腕方向未涵蓋七軸的全部逆運動學解。

## 4　何時值得引入閉迴路學習？

**先驗可觀測性與修正效果。** [本組放手回授測試](house-xy-yaw-release.md)中，介入前物理紀錄完全相同的 7 對各有 1 對改善、1 對退步，尚無淨增益。只有當新影格能揭露持物偏移，且教師能重複示範可行修正時，才比較一次有界修正與閉迴路模仿學習。Chi 等 [Diffusion Policy: Visuomotor Policy Learning via Action Diffusion，IJRR 2025 卷期，2024 線上刊登，§2.3、圖 2](https://arxiv.org/pdf/2303.04137#page=3)（[DOI](https://doi.org/10.1177/02783649241273668)）以近期觀測重規劃，只執行預測序列的前段。本組 30 Hz 影像配 60 Hz 物理，每張新影格只計一次觀測。

**再評估殘差強化學習。** 若量測與安全重播已可靠、失敗集中於可觀測的短接觸階段，且規則或模仿修正仍反覆失敗，再比較凍結基線後的限幅接觸位置或轉角修正。Ankile 等 [From Imitation to Refinement – Residual RL for Precise Assembly，ICRA 2025，§II、圖 1、表 I](https://arxiv.org/pdf/2407.16677#page=2)（[DOI](https://doi.org/10.1109/ICRA55743.2025.11127442)）以含物件姿態的模擬狀態訓練逐步殘差，再另行蒸餾影像策略。本組學生只讀允許的影像與自身關節。固定測試家族、可見輸入與步數預算，比較無修正、規則、閉迴路模仿與殘差策略的完整成功數及意外碰撞。先排除量測與解算疑點，再投入訓練。
