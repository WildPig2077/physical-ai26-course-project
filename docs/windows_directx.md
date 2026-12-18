# Windows DirectX 12 自訂啟動參數

WSL 的 Linux Isaac Sim 使用 Vulkan；本入口執行 Windows 原生 Isaac Sim。
Windows Python 與 WSL 的虛擬環境分開安裝，Windows 專案副本也不會自動同步。

`scripts/sim_python_windows.cmd` 只設定環境並將參數交給 Isaac Sim 的
`python.bat`。不預設 task、裝置、相機、錄製、資料集名稱或續錄。

## 本機前置設定

- Windows 原生 Isaac Sim，預設位置 `C:\isaacsim-5.1.0`。不同位置可先設定
  `ISAAC_SIM_PATH` 環境變數，指向含有 `python.bat` 的目錄。
- 專案與 Isaac Lab 子模組放在 Windows 可用的專案目錄。
- 該 Windows Python 環境已安裝專案依賴；本機額外套件位於專案的
  `python-deps`，LeIsaac 原始碼位於 `vendor` 時也會加入 Python 搜尋路徑。
  此入口不負責安裝套件。
- 本機驗證使用 `C:\physicalai-local` 副本、Isaac Sim 5.1、Python 3.11、
  RTX 5070 Ti。Windows 的 h5py 使用 3.15.1。

## 從 WSL 下指令

以下是可直接使用的本機範例，所有參數皆可自行調整：

```bash
cmd.exe /c 'C:\physicalai-local\scripts\sim_python_windows.cmd' \
  scripts/teleop.py \
  --task HCIS-ToyBlocksCollection-SingleArm-v0 \
  --teleop_device keyboard \
  --num_envs 1 --num_demos 20 --sensitivity 0.5 --seed 42 \
  --device cuda --enable_cameras \
  --kit_args=--/app/vulkan=false \
  --record --use_lerobot_recorder \
  --lerobot_dataset_repo_id local/my-keyboard-v1
```

- 練習而不錄製：移除 `--record`、`--use_lerobot_recorder` 與資料集參數。
- 指定續錄：加入 `--resume`；入口不會自行判斷或追加。
- 更換資料集：修改 `--lerobot_dataset_repo_id`。資料保存在 Windows 專案的
  `datasets/<namespace>/<name>`，不會自動上傳。
- 自動操作：將腳本換成 `scripts/datagen/generate.py`，移除
  `--teleop_device`、`--sensitivity`；`--num_demos` 此時表示嘗試數。
- 鍵盤操作需要視窗，不要加 `--headless`。點選模擬器畫面，按 B 開始，
  N 標記成功並保存，R 放棄並重置。手動模式的 `--num_demos` 是保存筆數。
- 既有資料集使用新名稱或明確指定 `--resume`，避免初始化時發生名稱衝突。

列出腳本全部參數：

```bash
cmd.exe /c 'C:\physicalai-local\scripts\sim_python_windows.cmd' scripts/teleop.py --help
```

## 從 Windows PowerShell 下指令

在 Windows 專案根目錄執行：

```powershell
.\scripts\sim_python_windows.cmd scripts/teleop.py --task HCIS-ToyBlocksCollection-SingleArm-v0 --teleop_device keyboard --device cuda --enable_cameras --kit_args=--/app/vulkan=false --sensitivity 0.5
```

需要多個 Kit 設定時，可在 Windows PowerShell 將它們放在同一個引號內：
`--kit_args "--/app/vulkan=false --/renderer/multiGpu/enabled=false"`。

## 驗證範圍

Windows 原生參數傳遞測試已確認自訂筆數、速度、資料集名稱與 DX12 設定
原樣傳入，且不會自動開啟錄製或續錄；`teleop.py --help` 已通過。
此入口調整未重新啟動 GPU 場景或錄製資料，以免干擾既有操作。
