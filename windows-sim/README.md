# 原生 Windows 模擬與錄製

完整實驗操作見 [EXPERIMENT.md](EXPERIMENT.md)，包含 Windows 原生 ACT 訓練、資料驗證與 rollout。

沿用課程 PDF §5.4.2 的 `scripts/teleop.py`，參數、任務、鍵盤控制與 recorder
完全相同。只有安裝／啟用環境和 shell 語法不同；不用修改 teleop 程式。

這個資料夾提供 Windows PowerShell 5.1 的安裝與啟動入口。WSL 的
`.venv-sim` 不能在 Windows 使用，也不要直接安裝 Linux 的 `requirements-sim.txt`。

## 從 WSL 匯出

在專案根目錄執行（目的地必須尚未存在）：

```bash
python windows-sim/export_from_wsl.py /mnt/c/physical-ai26-sim
```

匯出包含目前工作目錄的模擬器原始碼、已追蹤場景素材、scripts、eval，以及本機
Isaac Lab 子模組原始碼。排除環境、帳密、資料集與訓練權重；不會自動同步後續修改。
`source-version.json` 記錄匯出版本。目的地已存在時請選新資料夾，以免覆蓋錄製成果。

## 在 Windows PowerShell 執行

使用 Windows 11、NVIDIA RTX 驅動與 Windows 版 Git、uv。建議至少預留 50 GB；
安裝會下載數十 GB。使用官方 Windows Python 3.11，uv 建立獨立環境。執行 setup 代表接受 NVIDIA Isaac Sim
EULA 與隱私同意。首次啟動還需要下載資源及編譯 shader。

```powershell
cd C:\physical-ai26-sim
powershell -ExecutionPolicy Bypass -File .\windows-sim\setup.ps1
# 相當於 PDF 的 make launch-sim
powershell -NoExit -ExecutionPolicy Bypass -File .\windows-sim\shell.ps1
# 在新開的 simulator shell 內執行
$env:HF_USER = 'YOUR_HF_USER'
python scripts/teleop.py --task HCIS-CupStacking-SingleArm-v0 --teleop_device keyboard --device cuda --enable_cameras --record --use_lerobot_recorder --lerobot_dataset_repo_id "$env:HF_USER/cup-stacking-teleop" --num_demos 20
```

上述用單行避免 Bash 的 `\` 與 PowerShell 換行字元不同。
視窗取得鍵盤焦點後，按 B 開始，W/S、A/D、K/J 平移，H/L、U/I、E/Q 旋轉，
C/M 開／關夾爪，N 儲存並重置、R 放棄並重置；每次重置後重新按 B。
只在成功時按 N；沿用課程腳本，手動錄製不會自動替你判定任務成功。

若缺少 uv：`winget install --id astral-sh.uv -e`，安裝後重開 PowerShell。
若缺少 Git：`winget install --id Git.Git -e`。
若缺少 Python：`winget install --id Python.Python.3.11 -e --scope user`。
非預設 Python 路徑可傳給 setup：`-Python C:\path\to\python.exe`。
若需要 Hugging Face 登入，使用 Windows 環境的 `.\.venv-sim\Scripts\hf.exe auth login`；
不會從 WSL 複製 token。資料寫入 `C:\physical-ai26-sim\datasets\<user>\<repo>`。

模擬器安裝直接以根目錄 `requirements-sim.txt` 為版本來源，沿用
`scripts/install_sim_host.sh` 的 `--no-deps` 和七個 editable 原始碼套件。
`build_requirements.py` 依 `platform-policy.json` 產生 Windows 固定清單與來源雜湊，
不自動挑新版、不偷偷改寫原始版本。清單依 PyPI／NVIDIA／PyTorch／Git 來源分組安裝。
`requirements-windows.json` 記錄每項保留與排除原因；只排除 Linux 介面／CUDA 分拆套件、
可選 Pink/OpenXR 控制器堆疊與未支援的 GPU/解碼擴充，另列 Windows 必要工具，並補上原 freeze 漏列的 num2words 依賴 docopt。
這不代表 GR00T 等所有模型已支援原生 Windows。

安裝後 `check_sim_dependencies.py` 檢查每個固定版本、LeIsaac commit、七個 editable 套件，
並檢查執行依賴。原清單本來就存在的宣告衝突會明列警告；缺包、版本偏離及新的衝突仍失敗。
保留既有環境中清單外的套件，避免刪除使用者另裝的內容。
仍須實測 RTX 視窗、鍵盤與一筆完整 episode（MP4／Parquet）。
獨立啟動檢查（不錄製示範，預設最多等待 240 秒）：

```powershell
python windows-sim/check_startup.py --headless --enable_cameras --device cuda --task HCIS-CupStacking-SingleArm-v0
```

若 Windows 在 Vulkan 初始化時存取違規，可用相同指令追加
`--kit_args=--/app/vulkan=false`，明確測試 DirectX 12。這是渲染後端差異，
不是套件版本或任務策略的修改；不能將套件核對通過當成完整模擬成功。

可先檢查所有固定套件的安裝計畫（可能下載中繼資料，不保證原生編譯或執行成功）：
`powershell -ExecutionPolicy Bypass -File .\windows-sim\setup.ps1 -ResolveOnly`。

NVIDIA 套件下載逾時時可直接重跑 setup，保留環境與 uv 快取。
預設 HTTP 讀取等待 600 秒、重試 5 次、同時下載 2 個；可透過
`UV_HTTP_TIMEOUT`、`UV_HTTP_RETRIES`、`UV_CONCURRENT_DOWNLOADS` 自訂。
已完成且有效的快取可重用，尚未完成的套件下載可能需要重新開始。

參考：[Isaac Lab Windows／Python 安裝](https://isaac-sim.github.io/IsaacLab/v2.3.1/source/setup/installation/pip_installation.html)、
[Isaac Sim 5.1 系統需求](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/requirements.html)。
