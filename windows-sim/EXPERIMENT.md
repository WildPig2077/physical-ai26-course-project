# Windows 完整實驗流程：Cup Stacking／ACT

本流程全程使用原生 Windows PowerShell；不用在 WSL 或 Docker 啟動模擬器。
資料蒐集沿用課程 PDF §5.4.2 的 teleop 程式、參數和鍵盤操作，評估沿用公開 eval。
這是專案的 Windows 移植流程，尚未通過端到端驗證；不是課程已測試的 Linux 安裝步驟。
目前已依原始 requirements-sim.txt 完成 Windows 模擬套件安裝與版本核對，
DirectX 12 下 Isaac Lab／任務註冊載入通過；GUI、完整場景、錄製與訓練仍未驗證。
詳細版本、平台差異和驗證限制見 [BASELINE.md](BASELINE.md)。

## 1. 一次性安裝

以下都在 **Windows PowerShell** 執行。專案副本已建立於 `C:\physical-ai26-sim`。
先安裝所需工具；已安裝者可略過。

```powershell
winget install --id Python.Python.3.11 -e --scope user
winget install --id astral-sh.uv -e
winget install --id Git.Git -e
```

安裝若要求 Windows 權限，須由使用者處理提示；若系統拒絕，停止並確認原則，勿停用防護。
安裝後重開 PowerShell，再確認：

```powershell
nvidia-smi
uv --version
git --version
& "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe" --version
cd C:\physical-ai26-sim
powershell -ExecutionPolicy Bypass -File .\windows-sim\setup.ps1
powershell -ExecutionPolicy Bypass -File .\windows-sim\setup-general.ps1
```

setup 安裝獨立 `.venv-sim`（Isaac Sim 5.1、課程 Isaac Lab、LeIsaac、LeRobot、PyTorch），
執行代表接受 Isaac Sim EULA／隱私同意，會下載數十 GB。
setup-general 安裝獨立 `.venv`（ACT 訓練與資料驗證），不安裝 Linux FlashAttention wheel。
這兩者取代 Linux 的 install-sim／install-gen；請勿在 Windows 執行 `make launch-isaaclab-glowsai-4090`。
目前流程只涵蓋 ACT；GR00T 等其他模型須另驗證相依套件。

## 2. 先驗證模擬器

開啟模擬器終端（相當於 PDF 的 make launch-sim）：

```powershell
cd C:\physical-ai26-sim
powershell -NoExit -ExecutionPolicy Bypass -File .\windows-sim\shell.ps1
```

在該終端執行：

```powershell
python -c "import sys,torch; print(sys.executable); print(torch.cuda.is_available()); print(torch.cuda.get_device_name(0))"
python scripts/teleop.py --task HCIS-CupStacking-SingleArm-v0 --teleop_device keyboard --device cuda --enable_cameras
```

必須看到桌面、機器手臂、杯子，B 後鍵盤可控制，且無 RTX renderer 建立失敗、GPU solver fallback。
首開需要下載資源、編譯 shader；不要同時開多個實例。測試完成關閉視窗或 Ctrl+C。
CUDA True 只證明計算可用，不代表 RTX 相機可用。

## 3. 錄製 20 筆示範

仍在模擬器終端，把 YOUR_HF_USER 換成自己的名稱：

```powershell
$env:HF_USER = 'YOUR_HF_USER'
python scripts/teleop.py --task HCIS-CupStacking-SingleArm-v0 --teleop_device keyboard --device cuda --enable_cameras --record --use_lerobot_recorder --lerobot_dataset_repo_id "$env:HF_USER/cup-stacking-teleop" --num_demos 20
```

使用單行避免 PDF 的 Bash `\` 換行語法；PowerShell 環境變數使用 `$env:HF_USER`。
這些是原本的 CLI 參數。

| 按鍵 | 動作 |
|---|---|
| B | 開始控制與該回合錄製；每次重置後再按 |
| W／S | 世界座標 +y／−y |
| A／D | −x／+x |
| K／J | +z／−z |
| H／L | Pitch −／+ |
| U／I | Roll −／+ |
| E／Q | Yaw −／+ |
| C／M | 開／關夾爪 |
| N | 儲存回合並重置 |
| R | 放棄回合並重置 |

視窗需有鍵盤焦點。只有完成疊杯才按 N；腳本不會自動阻止你儲存失敗回合。
20 是起始測試資料量，不保證足以訓練成功。
資料在 `datasets\YOUR_HF_USER\cup-stacking-teleop`，應包含 meta、data、videos。
正式蒐集前先用另一個 repo 名稱錄 1 筆，確認兩台相機 MP4、Parquet、episode 數均正常。
不要假設重新執行同 repo 會自動接續；正式重錄應使用新 repo 名稱。

## 4. 檢視與驗證資料

另開新的 PowerShell，一般環境與模擬器環境不要疊加啟用：

```powershell
cd C:\physical-ai26-sim
Set-ExecutionPolicy -Scope Process Bypass
. .\.venv\Scripts\Activate.ps1
$env:HF_USER = 'YOUR_HF_USER'
python -c "import sys; print(sys.executable)"
lerobot-dataset-viz --repo-id "$env:HF_USER/cup-stacking-teleop" --root "datasets/$env:HF_USER/cup-stacking-teleop" --episode-index 0 --num-workers 0
```

抽查頭、中、尾幾個 episode：兩個相機可讀、動作連續、起訖正確、最後確實完成任務。
如果影片解碼失敗，先處理 PyAV／解碼相依套件，不要跳過後直接訓練。

```powershell
python scripts/store.py ingest --dataset "datasets/$env:HF_USER/cup-stacking-teleop"
New-Item -ItemType Directory -Force my_specs
Copy-Item specs/cup_stacking/*.ttl my_specs/
```

編輯 my_specs 三個檔案，把每個 TODO 換成實驗需求，數字不用引號。
涵蓋物件位置、光照與顏色指稱；範圍應根據任務設定、資料與研究問題決定。
完成後：

```powershell
python scripts/store.py verify --store stores/cup-stacking-teleop --spec my_specs/object_pose.ttl my_specs/image_augmentation.ttl my_specs/object_property.ttl
python scripts/store.py explore --store stores/cup-stacking-teleop
```

驗證報告供診斷覆蓋不足，不等於保證模型成功。不要保留 TODO 或隨意填數字來讓檢查通過。

## 5. 訓練 ACT

仍在一般環境，使用本機資料、PyAV 解碼、num_workers=0，先做 100 steps 測試：

```powershell
lerobot-train --dataset.repo_id="$env:HF_USER/cup-stacking-teleop" --dataset.root="datasets/$env:HF_USER/cup-stacking-teleop" --dataset.video_backend=pyav --policy.type=act --policy.device=cuda --policy.chunk_size=100 --policy.n_action_steps=100 --batch_size=4 --num_workers=0 --steps=100 --save_freq=100 --output_dir=outputs/train/act_cup_smoke --job_name=act_cup_smoke --wandb.enable=false --policy.push_to_hub=false
```

確認 loss 有限、資料正常讀取、GPU 運作、checkpoint 成功寫出。再用新的輸出路徑跑正式基準：

```powershell
lerobot-train --dataset.repo_id="$env:HF_USER/cup-stacking-teleop" --dataset.root="datasets/$env:HF_USER/cup-stacking-teleop" --dataset.video_backend=pyav --policy.type=act --policy.device=cuda --policy.chunk_size=100 --policy.n_action_steps=100 --batch_size=4 --num_workers=0 --steps=100000 --save_freq=20000 --output_dir=outputs/train/act_cup_v1 --job_name=act_cup_v1 --wandb.enable=false --policy.push_to_hub=false
```

batch_size=4 是起始設定，顯存不足再降低。正式步數按預算與學習曲線決定，以上不是收斂保證。
若要依課程記錄 W&B：先 `wandb login`，再將 wandb.enable 改 true。
關閉自動上傳讓本機流程不依賴 Hub 登入；要分享成果時才 `hf auth login` 並上傳。
輸出目錄必須未存在。測試訓練不要與正式訓練共用目錄。

## 6. 在原生 Windows 評估

訓練結束後，切回步驟 2 的模擬器終端，或重新啟動 shell.ps1：

```powershell
python scripts/rollout.py --task=eval/cup_stacking_eval.py --policy_type=lerobot-act --policy_checkpoint_path=outputs/train/act_cup_v1/checkpoints/last/pretrained_model --device=cuda --enable_cameras --eval_rounds=50
```

先以 eval_rounds=2 檢查 checkpoint 載入、動作與相機，再做 50 回合正式評估。
checkpoint 路徑需包含 config.json、model.safetensors 和訓練輸出的 processor／統計資料，
不要只複製單個權重檔。記錄成功次數／總回合、設定、版本及輸出日誌。
不要修改公開 eval 來提高成功率。

## 7. 根據失敗補資料

回到一般環境。rollout 結束會印出實際 JSONL 路徑，替換下方檔名：

```powershell
python scripts/store.py compare --store stores/cup-stacking-teleop --spec my_specs/object_pose.ttl my_specs/image_augmentation.ttl my_specs/object_property.ttl --rollout-log outputs/rollout/ACTUAL_TIMESTAMP.jsonl
```

根據失敗位置、光照、任務指稱，建立新資料版本補蒐；重新 ingest、verify、訓練 v2、
以相同公開評估條件重測。ACT 不讀文字，顏色指稱軸仍可做資料分析，但不能據此宣稱
ACT 學會語言泛化。正式比較保留相同模型、訓練預算和評估條件，盡量只改一個因素。
交付包含資料版本、spec、驗證報告、訓練設定／曲線、checkpoint、評估日誌、示範影片與改善分析。

## 來源與限制

- 課程 PDF §4、§5.4.2；專案 docs/data_collection.md、data_verification.md、lerobot_training.md、rollout.md。
- [Isaac Sim 5.1 Windows Python 安裝](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/install_python.html)：Python 3.11；Windows 可能需要啟用長路徑支援。
- [Isaac Lab 2.3 Windows 安裝](https://isaac-sim.github.io/IsaacLab/v2.3.1/source/setup/installation/pip_installation.html)。
- 本流程一般環境只裝 ACT 所需套件與驗證工具，不等同 Linux 全模型鎖定環境；套件解析結果可能不同。
- 本機端到端尚未完成；遇到第一個錯誤先保留完整輸出並處理，再進下一階段。
