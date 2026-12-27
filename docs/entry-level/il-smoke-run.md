# D 學生模型開發｜T027 試訓與 T028 載入

**合成前測已跑通，交接樣本尚未驗收。** 2026-12-27 本機用合成資料試訓 ACT、重載 checkpoint，並在 Isaac Sim 走完一回合。全程開爪、逾時失敗。這些資料和權重只用來檢查介面，不列入正式示範、成績或泛化比較。

[任務清單](tasks.md)與[驗收矩陣](validation-matrix.md)規定先等 E 的 T024 回讀、T025 八維重播和 T026 比對通過。下列合成測試可獨立執行，無需掛載真值、教師檔案或交接樣本。正式選模和預算留給 T037。

## 合入 #44 後的離線回歸（2026-12-27）

本組將 `main` 的 `289cbfc` 合入 `0a57641`，在 `bb82782` 測試。Windows、Python 3.11、LeRobot 0.4.4、Isaac Lab `4df6560`，由專案根目錄執行。前兩組使用同一 Python 環境，最後一組用含 `pxr` 的獨立環境。

```powershell
python -m pytest -q tests --ignore=tests/test_episode_buffers.py --ignore=tests/test_bridge_collision.py -rs
python -m pytest -q -s tests/test_episode_buffers.py -rs
# 切換到安裝 usd-core 的環境
python -m pytest -q tests/test_bridge_collision.py -rs
```

三組分別通過 245、3、6 項，合計 **254 項及 5 項子測試**，無跳過。涵蓋真實 LeRobot 合成資料回讀、ACT 跨回合遮罩、輸入欄位隔離及 #44 的寫入索引與對帳。第二組初次用預設擷取時，Windows 在影片編碼中止（`0xc0000008`）。以 `-s` 關閉 pytest 輸出擷取後連跑三次均通過，僅計一次。未更改編碼器或測試斷言。

解壓 [D 證據包](https://github.com/WildPig2077/physical-ai26-course-project/releases/tag/d-act-0a57641) 後核對清單中的 13 個檔案，在解壓目錄執行 `python verify.py`。舊批次 8 次更新、重載差 0、3,600 筆命令全程開爪及成功 0 / 1 均可重現。整合版未重跑 CUDA 訓練或 Isaac Sim。T027、T028 仍待 T026 放行的交接樣本，正式模型與訓練預算未定。

## 合成訓練與模擬實測（2026-12-27，基準 5b4eee9）

在 `main` 的 `5b4eee9` 重跑下方合成腳本，批號改用 `d01`。LeRobot 0.4.4、PyTorch 2.7.0+cu128、Isaac Lab `4df6560`、Isaac Sim 5.1.0。兩個程序均以 0 退出，訓練和 Rollout 未掛載外部標籤。

- T027 重跑 8 次更新，首末批損失 100.0142 → 18.1496，動作頭權重的最大絕對變化量約 7.50 × 10⁻⁵，同一筆觀測重載前後的八維輸出最大差 0。見 `outputs/entry-level/us3/t027/d01/result.json`。
- T028 用該批 checkpoint 副本執行此分支的 `scripts/rollout.py`。與下方指令相同的單環境、seed 17、預設 100 步、未啟用時間集成，另用本機無視窗包裝關閉鍵盤和額外視窗，觀察輸入及命令。未載入 #45、未替換動作。雙路 480 × 640 RGB 與九維關節位置齊全，3,600 筆八維命令皆有限，夾爪輸出 +1.0559 至 +1.0816，全程開爪，60 模擬秒逾時，成功 0 / 1。見 `outputs/entry-level/us3/review/roll.log`、`rollout.npy` 和 `outputs/rollout/20261227-195421.jsonl`。
- 其餘量測引自先前本機實驗。實際交接資料、正式教師與泛化能力均待驗證。

## T027　合成試訓

依[訓練指南 §4](../lerobot_training.md#4-policies)選 ACT，採 LeRobot 0.4.4 的資料讀取、更新、儲存和重載介面，隨機初始化 ResNet-18。模型只讀當步前視與腕部 RGB、七軸和雙指位置。文字只檢查資料一致性。訓練另傳八維標籤與補齊遮罩，推論不傳。禁止加入物件真值、教師速度、深度與未來影格。

從專案根目錄執行。先用一般環境跑 [CPU 測試](../../tests/test_toy_blocks_act_smoke.py)，安裝 LeRobot 與 PyAV 才會執行影片回讀項目。再用單張 CUDA GPU 跑[合成腳本](../../scripts/diagnostics/toy_blocks_act_smoke.py)。歷史環境為 Windows、RTX 5070 Ti Laptop、PyTorch 2.7.0+cu128、PyAV 15.1.0。每次用新名稱，腳本拒絕既有目錄。

```powershell
python -B -X utf8 -m pytest -p no:cacheprovider -q tests/test_toy_blocks_act_smoke.py
python -B -X utf8 scripts/diagnostics/toy_blocks_act_smoke.py --run s0-ok
```

以下為歷史試跑設定與實測值，重跑時另記版本、退出碼及 result.json。

- 兩段各 160 幀，以移動色塊、模擬延遲的九維量測、七軸絕對角度與開閉爪標籤組成。共 320 列，640 張影像。seed 42，batch 2，8 次參數更新。停用 Hub 推送、預訓練下載與 W&B。
- 每段可取 `160 − 100 + 1 = 61` 個完整片段，共 122 個。抽到的 16 個片段全在單一回合內，末幀另查其後 99 筆補齊遮罩。雙路影像各為 `[2,3,480,640]`、狀態 `[2,9]`、標籤 `[2,100,8]`。
- 首末批 loss 100.0142 → 18.1495，其中 L1 為 1.0617 → 0.9265，KL 為 9.8952 → 1.7223，總和採 L1 + 10 × KL。這些是不同批次的訓練值，降幅主要來自 KL。訓練含讀取 1.49 秒，程式內總耗時 13.79 秒，PyTorch 配置峰值 1,418 MiB。單一輸入存檔前後八維輸出最大差 0。
- 輸出在 `outputs/entry-level/us3/t027/s0-ok/`。保留 `result.json`、`dataset/`、`train/checkpoints/000008/` 下的權重、訓練狀態及前後處理器。初次報告誤讀非張量的 shape，修正後完整重跑，退出碼 0。

## T028　雙相機自主執行

依[Rollout 指南](../rollout.md)與[積木評測](../../eval/toy_blocks_collection_eval.py)，60 秒內三顆積木根節點須同時達標。以下為[原版入口](../../scripts/rollout.py)的對應用法，在已啟用的模擬器環境執行，保留圖形介面與鍵盤支援。Rollout 載入時可能移除 `config.json` 的 `use_peft`，先複製到新目錄保留原件。

```powershell
$root = 'outputs/entry-level/us3'
$ck = "$root/t027/s0-ok/train/checkpoints/000008/pretrained_model"
$copy = "$root/t028-inspect"
if (Test-Path -LiteralPath $copy) { throw '請換用新的輸出目錄' }
Copy-Item -LiteralPath $ck -Destination $copy -Recurse
$env:HF_HUB_OFFLINE = "1"
python -B -X utf8 scripts/rollout.py --task eval/toy_blocks_collection_eval.py --policy_type lerobot-act --policy_checkpoint_path $copy --device cuda:0 --seed 17 --enable_cameras --num_envs 1 --eval_rounds 1
```

本機實測從 `main` 的 `ace4794` 開始，另讀 [#45 的 Rollout](https://github.com/WildPig2077/physical-ai26-course-project/pull/45)（`aa00332`）與 [#43 的 T039](https://github.com/WildPig2077/physical-ai26-course-project/pull/43)（`98eaf53`）。使用 Isaac Sim 5.1.0、D3D12、`--headless` 與 `--toy_blocks_measurements`。本機量測程式關閉鍵盤與額外視窗，觀察輸入、模型推論和送出的命令，未替換動作或注入姿態。公開評測檔雜湊與基底相同。量測使用的實際參數保留於各次 `manifest.json`。

| 本機實測，兩次均退出 0 | 完整回合 | 短回合重設診斷 |
|---|---:|---:|
| 環境數 × 同步輪數 | 1 × 1 | 2 × 2，最後只計 1 個環境 |
| 成功／有效回合，另列中止與缺測 | 0/1，0、0 | 0/3，0、0 |
| 每回合模擬時間與控制步數 | 60 s、3,600 步 | 0.5 s、30 步 |
| 計入的八維命令／含 reset 的軌跡列 | 3,600／3,601 | 90／93 |
| ACT 前向推論次數（按批次） | 36 | 2 |

1. 雙相機分別由 RGB 轉成 `[N,3,480,640]`，狀態為七軸與雙指位置 `[N,9]`。載入訓練時的標準化與反標準化設定。LeRobot 額外產生空動作及預設狀態欄，已核對其值。外部真值與教師速度均未輸入。
2. 本次 `chunk_size = n_action_steps = 100`。第 1、101、201…步重新預測，每次產生 100 筆命令，以 60 Hz 逐步送出，約每 1.67 模擬秒更新一次決策。短回合在重設時清掉剩餘 70 步，下一輪首步重新推論。
3. T040 的每筆命令與步前九維狀態均與執行時保存的資料相符。完整回合夾爪輸出介於 +1.055 和 +1.081，依[二元夾爪設定](../../packages/simulator/src/simulator/tasks/template/single_arm_franka_cfg.py)全程開爪。T039 讀回逾時失敗，完成時間與兩項 Jerk 均留空。
4. 額外以 4 組保存的雙相機畫面和關節狀態跨程序重算 400 筆命令。預設離線環境下，七軸最大差 1.90 × 10⁻⁶ rad，夾爪數值最大差 9.01 × 10⁻⁵，開合方向相同。未證明跨程序逐位元一致，也未用這些數值設定正式重播容差。

執行後核對 `outputs/rollout/<時間戳>.jsonl` 的回合結果及終端輸出。上表來自另加量測的歷史版本，原版指令只重現載入和回合流程。歷史資料在原工作樹的 `outputs/entry-level/us3/t028/{episode,batch}/`，含 `checks.json`、`T039.json` 與原始軌跡。

## 推論間隔與相機頻率的歷史前測

以下均為 **2026-12-27 本機診斷**。維持[官方雙相機](../../packages/simulator/src/simulator/tasks/template/single_arm_franka_cfg.py)各 30 Hz、控制 60 Hz 作基準。可先比較同一模型每 100 步和每 2 步重新推論的表現，再決定是否需要每步推論或另測 60 Hz 相機。後者須另列條件，公開評測維持原檔。

- **重新推論間隔。** 固定合成權重、每次預測 100 步。以 `--policy_action_horizon` 設 100、6、3、2，各跑 3,600 步一次。前向次數依序為 36、600、1,200、1,800（步數除以間隔）。本次 1,800 組新影像出現後，若變化持續，平均等到下次推論的模擬時間各為 816.7、33.3、16.7、0 ms。每 2 步剛好對齊本次相機相位。每步推論另測時間集成係數 0.01，未證明抓放改善。
- **推論與迴圈。** 每步重算且不做時間集成時，從取得觀測到 CPU 可用命令，原路徑與本機 CUDA Graph 版本平均各 22.25、9.42 ms（各一回合，排除 6 個存圖步）。後者完整決策間隔平均 34.84 ms，仍超過 1,000 ÷ 60 ≈ 16.67 ms。合成策略未學會抓取，無法據此決定最佳間隔。
- **30 與 60 Hz。** 同一前測模型每步完整推論，固定 60 Hz 物理與渲染，依 30、60、60、30 Hz 各跑一回合。每回合新畫面由 1,800 增至 3,600 組，兩回合等權平均的雙相機讀取由 0.598 增至 1.099 ms／步，完整迴圈由 34.417 增至 34.662 ms／步。兩組皆 0/2 成功，流暢度未見一致改善。獨立移位測試中，雙相機當步達穩定變化量 90% 的次數由 6/12 提高至 12/12，無法證明命令修正方向正確。

**錄製成本。** [#44](https://github.com/WildPig2077/physical-ai26-course-project/pull/44) 的 `9451a57` 獨立診斷，單環境重播同一段 1,615 筆八維命令。兩組每秒都寫 60 列，略過前五步，各保存 1,610 列，雙路 AV1。以下取每組兩回合等權平均，總時間含錄製、編碼與收尾，排除冷啟動、場景準備及離線核對。1 MB 為一百萬位元組。

| 相機更新率（本機對照） | 每台不同來源影格／回合 | 編碼前 PNG（MB） | 成品（MB） | 可供回讀總時間（實秒） |
|---|---:|---:|---:|---:|
| 30 Hz 預設 | 806 | 1,210.64 | 12.260 | 109.81 |
| 60 Hz 候選 | 1,610 | 1,210.20 | 12.279 | 104.55 |

成品增幅約 0.15%（60 Hz 平均除以 30 Hz 平均再減一）。錄製時間波動大，不能推論提速。另批僅提高相機至 90、120 Hz 時實際仍為 60 Hz。連同物理、渲染和保存一起改成 60、90、120 Hz，各一次耗時 99.44、146.45、198.94 實秒，成品 12.284、18.480、24.797 MB，釋放後落點也改變。不同物理步長須分批比較。

歷史證據位於原工作樹 `outputs/entry-level/us3/` 的 `t028-horizons/comparison.csv`、`t028-h1-budget/summary.csv` 及 `t028-rgb-rate`、`t028-record-rate`、`t028-record-high` 各自的 `results.md`。只保留摘要，未加入診斷變體或改動錄製設定。

## T026 通過後才執行的交接流程（待驗）

1. 只選 E 放行的成功訓練段，核對批號、來源步、切分、版本和 LeRobot v3 欄位。只掛載已隔離的學生資料集，確認模型特徵僅有雙 RGB、九維位置與八維目標，排除失敗段、真值旁檔與合成資料。
2. 依[官方訓練指南](../lerobot_training.md)用本機 `lerobot-train`，替換以下資料集 ID、路徑及新批號。使用支援符號連結的環境。這條路徑採官方抽樣，與合成腳本的完整窗口抽樣分開記錄。

```powershell
$env:HF_HUB_OFFLINE = '1'
$env:HF_DATASETS_OFFLINE = '1'
$env:WANDB_MODE = 'disabled'
lerobot-train --dataset.repo_id=local/approved-train --dataset.root=datasets/local/approved-train --dataset.video_backend=pyav --policy.type=act --policy.device=cuda --policy.chunk_size=100 --policy.n_action_steps=100 --policy.pretrained_backbone_weights=null --policy.push_to_hub=false --wandb.enable=false --seed=42 --steps=8 --batch_size=2 --num_workers=0 --save_freq=8 --eval_freq=0 --output_dir=outputs/entry-level/us3/approved-01/train
```

3. 確認退出碼 0、loss 有限、權重與兩個 processor 齊全，將 T028 指令中的 `$ck` 換成該批 `train/checkpoints/000008/pretrained_model`、`$copy` 換成新目錄。核對無外部標籤時的兩路影像、九維狀態、反標準化後八維有限值、重設與回合終止。缺檔、異常或中止保留命令與原因，連同實際設定、退出碼、成敗和證據索引交 E 的 T029，不以合成前測替代驗收。
