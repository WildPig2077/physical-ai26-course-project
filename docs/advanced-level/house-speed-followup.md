# 屋頂已承重，為什麼仍會逾時？

[原 21 題與判分](house-xy-yaw-gaps.md) · [12 筆末窗量測](evidence/house-speed-followup.csv) · [偏心與偏航對照](house-offcenter.md) · [追蹤與接觸文獻](house-manipulation-literature.md)

**第 9403-19 題的紅頂在兩個相近的姿態間往返。** 雙指已離開，支撐始終存在。60 Hz 下每隔一步，屋頂速度又超過門檻。從起步重播同一份八維命令可以重現。這是本組開發題的物理診斷，原判定仍是 1,200 步逾時。

![第 9403-19 題的速度跨越每秒 15 mm 的門檻，支撐力同步起伏。第 9403-23 題的幅度較小。](evidence/roof-speed.png)

## 先確認動的是什麼

[逐步回讀](../../scripts/diagnostics/house_speed_followup.py)比較的是兩題各自最後半秒。9403-19 和 9403-23 都是兩件同時轉向的開發案例，擺位不同。圖中的每個點代表一個物理步，速率取質心線速度向量的大小，支撐力取橋對紅頂的垂直分量。原始軌跡只保存速率大小，速度方向以後續重播資料量測。

| 60 Hz 原始軌跡，最後 30 步 | 9403-19 逾時 | 9403-23 成屋 |
|---|---:|---:|
| 紅頂奇數步／偶數步平均速率（mm/s） | 15.619／6.092 | 4.281／3.214 |
| 奇數步／偶數步平均支撐力（N） | 0.910／1.052 | 0.979／0.982 |
| 同一頂點跨 1 步的最大位移（mm） | 0.21798 | 0.02540 |
| 同一頂點跨 2 步的最大位移（mm） | 0.000414 | 0.000335 |
| 當步全部條件合格 | 15/30 | 30/30 |

位移取 31 次位姿重建紅頂六個頂點，再找同一頂點的最大位移。第 19 題連續兩步就接近回到原位。若 30 Hz 影像一直落在 60 Hz 物理的同一相位，可能看不出往返。這也說明為什麼驗收要看每個物理步。

**不能用隔步交替概括所有逾時。** 在[首批十次承重逾時](evidence/house-passive-timeouts.csv)中，只有前視原版第 2、31 題的末 30 步奇偶速率範圍完全分離。第 2 題有 15 步超標，第 31 題兩組都超標。另測的 9403-19 和 9403-23 也都分離，卻只有前者逾時。原規則仍要求紅頂和橋的線速各嚴格低於 15 mm/s，連同其他條件持續 30 步。

## 固定命令重播，補量速度方向和受力位置

[固定命令重播](../../scripts/diagnostics/house_fixed_replay.py)從每題原始重設開始，重送 5 次預備命令，再逐筆送出第 19 題的 1,200 筆、第 23 題的 738 筆八維命令。命令保持 60 Hz、雙相機各 30 Hz。在 120 Hz 物理條件下，同一命令連用兩個物理步，總秒數不變。沒有從接觸中的快照起跑，也沒有用新影像重新規劃。

**60 Hz 重現了原本的物理運動。** 在每個命令時刻，兩題的關節角、角速度、兩件根位姿、線速與七路接觸量皆和原紀錄逐值一致。兩台相機的起步 RGB 均未與原圖逐像素相同。這項對照驗證固定命令重播，不可加算為另一批自主抓放。

| [末半秒結果](evidence/paired-summary.csv) | 物理步頻 | 紅頂峰速（mm/s） | 超速步數 | 相鄰質心速度向量點積為負 | 受力中心隔 1／2 步的平均距離（mm） |
|---|---:|---:|---:|---:|---:|
| 9403-19 | 60 Hz | 15.634 | 15/30 | 29/29 | 3.534／0.004 |
| 9403-23 | 60 Hz | 4.285 | 0/30 | 0/29 | 0.501／0.003 |
| 9403-19 | 120 Hz | 8.802 | 0/60 | 0/59 | 0.781／0.716 |
| 9403-23 | 120 Hz | 2.131 | 0/60 | 0/59 | 0.570／0.035 |

相鄰速度向量點積為負表示方向相差超過 90°。60 Hz 第 19 題的夾角為 92.62°～92.94°，未接近 180°。[末窗 180 筆取樣](evidence/paired-centres.csv)都有四個受力接觸點，受力中心為各點世界三維位置按正法向力大小的加權平均。全程每步記錄上限 128 點，實際最多 4 點，沒有缺步。此中心只以正法向力計算，不含切向摩擦。各點法向力投影至垂直軸後加總，與力矩陣同一分量的最大差小於 0.000001 N。表中距離量的是受力中心移動，紅頂本身的位移另見上表。

**用相同秒數比較。** 120 Hz 的每兩個物理步才對應 60 Hz 的一步。改取每筆命令執行完畢的時刻，第 19 題的受力中心隔一筆、兩筆命令平均移動 0.644 和 0.010 mm，奇偶命令的平均速率為 8.65 和 7.00 mm/s。仍可看到交替，幅度縮小，末窗沒有超速。

**有步長敏感性，仍不能單獨歸因。** [起步與軌跡差異](evidence/paired-deviation.csv)顯示，120 Hz 同名義重設，預備結束時兩題的紅頂中心與原位置已相差 0.000131、0.000565 mm。全程對齊命令時刻的最大偏差分別為 3.397、1.864 mm。兩條路徑經過的夾持與放置過程有差異。只看末窗，無法將原因限縮到最後支撐階段。

**再跑一次會一樣嗎？** 使用準備發布的程式，在同一台 RTX 5070 Ti Laptop GPU 重跑兩題與兩種步長。相較第一輪程式只移除一行未使用的匯入。按題號、步頻比對，含預備步共 5,844 個物理步及 7,954 筆接觸點，動作、物理量和接觸紀錄逐值相同。兩台相機的首圖像素有差異。[第二輪差異表](evidence/paired-deviation-repeat.csv)與[第一輪](evidence/paired-deviation.csv)只有軌跡檔的 SHA-256 欄不同。末窗摘要和受力中心表均逐位元相同。四次複測只用來確認可重現性，仍只有兩個擺位。

## 偏心或偏航足以解釋嗎？

[16 次被動堆疊](house-offcenter.md)將第 19 題末段量到的約 5.60 mm 偏心、−3.65° 偏航分開加回。紅頂從水平、靜止、離橋 3 mm 處落下，60 Hz 與 120 Hz 末半秒都沒有超速。60 Hz 第一個取樣的橋位已偏離目標約 1.11 mm。這組實驗只排除了這幾種釋放條件足以穩定重現問題的說法，不能排除放手時的傾角、餘速和接觸歷史。

## 文獻能幫我們判斷到哪裡？

- [NVIDIA PhysX 5.6.1 的解算迭代與 TGS](https://nvidia-omniverse.github.io/PhysX/physx/5.6.1/docs/RigidBodyDynamics.html#solver-iterations) 說明，在接觸約束下，位置迭代可包含幾何修正，速度迭代通常移除該偏置。模擬器回報的速度和整步位移差分可以不同。TGS 位置迭代有內部子步，把外部步頻改為 120 Hz 會另跑一條軌跡，不能還原原本 60 Hz 的內部子步。
- [NVIDIA 接觸點管理](https://nvidia-omniverse.github.io/PhysX/physx/5.6.1/docs/AdvancedCollisionDetection.html#persistent-contact-manifold-pcm) 說明物體運動時，接觸點會沿用或更新。即使接觸數相同，也不應假定同一陣列列號的點一路相同。受力中心移動可以來自各點所分配的力改變，不能直接解讀為接觸面滑移。
- [Omni Physics 107.3 的休眠與解算設定](https://docs.omniverse.nvidia.com/kit/docs/omni_physics/107.3/dev_guide/simulation_control/simulation_control.html#sleeping) 指出 GPU 的有效迭代數受其他清醒物體的設定影響。場景的最小與最大迭代數不足以反推每一步的實際迭代數。
- Tonge 等在 [Mass Splitting for Jitter-Free Parallel Rigid Body Simulation，ACM TOG 2012，§7 圖 6](https://www.researchgate.net/publication/254461861_Mass_splitting_for_jitter-free_parallel_rigid_body_simulation)（[DOI](https://doi.org/10.1145/2185520.2185601)）用逐幀動能評估物體落定後的微動。這提供了持續量測的依據。該文沒有評測本組的 TGS，原始 12 筆也缺少計算完整動能所需的角速度。

**對選模的影響。** 保留 60 Hz 的原始分數、真值判定及失敗軌跡。若只憑末張 RGB 訓練修正策略，模型可能收不到每隔一步的訊號。現有結果不足以把整類逾時歸因於模型、解算器或接觸幾何，暫不因這一題加入 RL 或放寬速度判定。

## 如何複核？

以下命令從專案根目錄執行。`batches` 含原始的 `yawgt48`、`yawrgb48`、`yawedge48`，`gap-run` 是[缺格實測](house-xy-yaw-gaps.md)的原始資料夾。CPU 回讀鎖定已公開的雜湊，輸出指定新路徑。重跑模擬會產生新的檔案，不能取代原始檔驗證。

```bash
python -B -m scripts.diagnostics.house_speed_followup --yaw-dir batches --gap-dir gap-run --out tail.csv
python -B -m pytest -q tests/test_house_speed_followup.py tests/test_house_offcenter.py
```

重播另外需要 [Isaac Sim 5.1.0 環境](reproducibility-checklist.md)、原始的 9403 批次（摘要、兩題的 NPZ 和兩鏡首圖）及未使用的輸出路徑。Windows 原測試另加 `"--kit_args=--/app/vulkan=false --d3d12 --/renderer/multiGpu/enabled=false"`。單獨的[被動堆疊](house-offcenter.md#重現)可直接從程式內建的幾何條件啟動，無須原始動作或權重。

```bash
out=outputs/advanced/command-check
for hz in 60 120
do
  python -B -m scripts.diagnostics.house_fixed_replay --archive gap-run/9403 --hz "$hz" --out-dir "$out/hz$hz" --headless --enable_cameras --device cuda:0 || exit 1
done
python -B -m scripts.diagnostics.house_fixed_replay_audit --archive gap-run/9403 --root "$out" --out "$out/tables"
python -B -m pytest -q tests/test_house_fixed_replay.py
```
