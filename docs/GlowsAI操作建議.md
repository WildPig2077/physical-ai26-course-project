# GlowsAI 操作建議｜Physical AI 期末專案

**本機優先。只有工作需要大量 GPU 運算或顯存（VRAM）時，才使用 GlowsAI。** 模型訓練和模擬都可依實際規模決定執行位置。

| 工作 | 建議執行位置 |
|---|---|
| 開發、文件、資料前處理、Ontology 驗證、結果分析 | 盡量在本機完成，事先準備好設定和要執行的指令。 |
| 小規模訓練、單次模擬或 rollout | 本機符合環境與硬體需求時，先在本機試跑。記錄顯存峰值與單次耗時。 |
| 大量平行模擬、長時間 GPU 訓練或高顯存推論 | 本機顯存不足，或按試跑速度推估無法在預定時間完成時，將這一段移至 GlowsAI。結果帶回本機分析。 |

第一次需要雲端時，先確認能連上課程 VM、完成對應工作的小規模測試、把成果帶回本機並停止計費。只做訓練時可跳過 VNC 與模擬器啟動步驟。

本文依 2026-12-12 查閱的課程簡報、平台文件及本專案 Makefile 整理。尚未以團隊帳號開機實測，實際餘額、機型、權限及費率以團隊後台為準。

## 1. 開機前先做好準備

1. 使用課程指定的 [Team 登入頁](https://platform.glows.ai/team/login)，確認網址包含 `/team`。若出現強制改密碼畫面，停在該頁，交由帳號負責人和組員協調。不要自行變更平台、SSH 或 VNC 密碼。
2. 到 **My Instances** 確認是否已有組員使用主機。先約定本次操作者、用途、最晚釋放時間與額度上限。不要關閉別人的主機。若使用同一筆額度，先確認剩餘點數及到期日。
3. 在本機 Bash 執行 `ssh -V`、`git --version` 和 `gh repo view WildPig2077/physical-ai26-course-project --json nameWithOwner`。先在本機準備好 VS Code 的 Remote - SSH 擴充套件。只有需要看桌面時才需要 VNC Viewer。
4. 先選好要測的 Git 提交與備份位置。共用 VM 不宜留下個人 GitHub、Hugging Face 或 W&B 的長效登入資料。登入資訊不放進指令、截圖、群組紀錄或 Git。

### 預估一次使用成本

| 單張 GPU | 顯存 | 公開 Credits／小時 | 30 分鐘 | 2 小時 | 若可用 50 Credits |
|---|---:|---:|---:|---:|---:|
| RTX 4090 | 24 GB | 0.49 | 0.245 | 0.98 | 約 102 小時 |
| L40S | 48 GB | 0.83 | 0.415 | 1.66 | 約 60 小時 |

以上只估算運算費，不含快照或額外儲存。課程提供的 50 單元是否等同可支用的 50 Credits、是否共用，請核對後台。**第一次建議先用一張 4090**，設定 30 分鐘提醒，屆時檢查進度及餘額。第一次建置可能超過半小時。碰到顯存不足時，先減少平行環境數，再評估 L40S。

## 2. 選對課程 VM

依 [課程簡報第 5 張](https://docs.google.com/presentation/d/1xPHm3gNNvLbX7aOWnY_xW5dfVLEa9XiBuskMbRsgxI8/preview?slide=id.g3bd715da743_0_327) 操作。

1. 在 **Create New** 選 **Pay-as-you-go → GPU**，Workload Type 選 **All**。確認區域、可用數量及每小時費率。
2. 選 **NVIDIA GeForce RTX 4090**，數量 **1**。在 **Official → Virtual Machine** 找到 **Isaac Sim 5.1.0 Isaac Lab 2.3.2**。另有名稱相近的 Isaac Sim Ubuntu 映像檔，請核對兩個版本。找不到指定映像檔時先停下確認。
3. 檢查 **Instance Ordered**、**Price/h** 及儲存選項。只有確認可以扣點才按 **Complete Checkout**。等 **My Instances** 顯示 **Running**，記下本次主機識別碼。

VM 預裝模擬軟體，專案仍有自己的套件版本與啟動方式。依專案文件，模擬優先採用下方的 Docker 流程，資料驗證與訓練則在 VM 主機的一般環境執行。

## 3. 從本機連到 VM

在 **My Instances** 展開這台主機的 SSH 連線資訊，使用平台提供的使用者名稱、主機與對外連接埠。平台登入密碼、VM 的 SSH 認證與 VNC 認證分開處理。不要把內部的 22 當成對外連接埠。

**本機 Bash**（Windows 可用 Git Bash）先貼上平台提供的 SSH Command。首次連線核對主機指紋。重新建立 VM 後若位置或指紋變更，先重新核對，保留 SSH 驗證。

**VS Code** 按 `Ctrl+Shift+P` → `Remote-SSH: Add New SSH Host`，貼上同一條 SSH 指令。再用 `Remote-SSH: Connect to Host` 連線，選 Linux。開啟遠端專案資料夾後，整合終端機會在 VM 上執行，儲存檔案也會直接修改 VM 上的副本。

**VM 終端機** 先做唯讀檢查。

```bash
whoami
hostname
nvidia-smi
df -h "$HOME" /var/lib/docker
command -v git make docker uv ffmpeg
docker info --format '{{.ServerVersion}}'
git --version
```

確認 GPU 型號、可用空間與 Docker 權限。若 SSH 登入為 root，課程 VNC 桌面使用 `glows`，請依簡報與專案說明確認是否需要 `su - glows`。切換後再查一次 `whoami` 和 `pwd`，避免把專案放在其他使用者無法讀取的目錄。

### 需要圖形介面時

鍵盤操作需要桌面。課程 VM 的 TurboVNC 使用顯示器 `:1`，VM 內部連接埠為 `5901`。若已具備 VNC 登入資訊且允許 SSH 轉送，可另開一個本機 Bash 終端機，依提示填入平台提供的連線資訊。

```bash
read -rp 'SSH 對外連接埠：' ssh_port
read -rp '使用者@主機：' ssh_target
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:15901:127.0.0.1:5901 -p "$ssh_port" "$ssh_target"
```

保持視窗開啟，在 TightVNC Viewer 的 Remote Host 填 `127.0.0.1::15901`。只需安裝 Viewer。沒有 VNC 密碼時先找帳號負責人，勿重設。若只跑自動示範，可先試第 4 節的無視窗模式。

## 4. 啟動專案並做最小測試

**在 VM 主機** 使用已獲授權的 Git 環境。若團隊已有工作副本，先查分支與未提交變更，不要直接覆蓋。新目錄才執行以下複製指令。

```bash
git clone --recurse-submodules https://github.com/WildPig2077/physical-ai26-course-project.git
cd physical-ai26-course-project
git status -sb
git rev-parse --short HEAD
git submodule status
```

私人 Repo 需要讀取權限。本機的 GitHub CLI 登入不會自動套用至 VM。若不想在共用 VM 登入 GitHub，且團隊允許傳送原始碼，可在本機已同步的 Repo 根目錄執行 `git bundle create course.bundle HEAD`，以 SCP 傳至 VM，改用 `git clone course.bundle physical-ai26-course-project`。進入目錄後執行 `git submodule update --init --recursive`。Bundle 只含已提交的主專案歷史，不含子模組內容，勿上傳至公開位置或加入 Git。此副本的 origin 指向本機檔案。

**模擬用終端機** 若目前啟用了 Conda，先執行 `conda deactivate` 直到退出。確認已了解專案 Docker 目標設定的 NVIDIA 授權與隱私同意選項，再依 GPU 擇一啟動。

| GPU | 在 VM 專案根目錄執行 |
|---|---|
| RTX 4090 | `make launch-isaaclab-glowsai-4090` |
| L40S | `make launch-isaaclab-glowsai-l40s` |

首次會初始化子模組、建置映像檔，再進入容器。主機的專案目錄掛載到容器的 `/workspace/physicalai`。容器有自己的 Python，主機上的兩個虛擬環境不會沿用。即使使用無視窗模式，這兩個 Make 目標仍有 VNC 與圖形驅動的掛載設定。

**在容器內** 以下只用疊杯試跑一次，不錄製、不上傳，也不代表小組已選題。

```bash
pwd
nvidia-smi
python scripts/datagen/generate.py \
  --task HCIS-CupStacking-SingleArm-v0 \
  --num_envs 1 --num_demos 1 --seed 42 \
  --device cuda --enable_cameras --headless
```

若能完成一次嘗試並列出成功或失敗，即可記錄模擬流程已跑完。抓取失敗與程式崩潰要分開回報。這次測試不驗證資料集寫入、模型效能或正式成功率。要開始正式錄製時，依 [資料蒐集說明](data_collection.md) 增加錄製參數，確認實際保存筆數。

**一般環境** 在相容的本機 Linux 終端機進入專案根目錄。需要雲端訓練時，改在 VM 主機終端機執行。確認未啟用 Conda，已安裝 uv、ffmpeg、make。首次執行 `make install-gen`，再以 `make launch-gen` 開啟環境。需要跑專案測試時用 `make install-dev` 和 `make test`。純文件編輯和一般測試優先在相容的本機環境完成，節省雲端額度。

## 5. 備份、釋放與交接

**關掉 VS Code、SSH、VNC，或退出 Docker 都不會釋放 GPU。** 工作完成後，按順序逐項確認。

- [ ] 等錄製或訓練完成寫檔。容器使用 `--rm`，離開前把要保留的檔案移至已掛載的專案路徑。正常 `exit` 後再從 VM 主機確認檔案與權限。
- [ ] 檢查 `datasets/`、`outputs/`、`checkpoints/`、`stores/` 與 `git status -sb`。容器的 LeRobot 資料集快取對應主機的 `datasets/`。**VM 主機磁碟在釋放後也會清除。**
- [ ] 將成果複製到已確認可持續保存的 DataDrive、經小組同意的 Hugging Face 位置或本機。若要下載到本機，在本機 Bash 執行下列指令。SSH 的連接埠參數是小寫 `-p`，SCP 用大寫 `-P`。

  ```bash
  read -rp 'SSH 對外連接埠：' ssh_port
  read -rp '使用者@主機：' ssh_target
  read -rp '遠端成果絕對路徑：' remote_path
  backup_dir=$(mktemp -d ./backup.XXXXXXXX) && echo "$backup_dir" &&
    scp -P "$ssh_port" -r "${ssh_target}:${remote_path}" "$backup_dir/"
  ```

- [ ] 在目的地實際開啟紀錄檔，核對資料集筆數及模型檔案。大型檔可比對 兩端的 SHA-256 雜湊值（Linux 或 Git Bash 用 `sha256sum`，macOS 用 `shasum -a 256`）。缺檔時先補傳。
- [ ] 確認同組沒有人正在使用該 VM，核對主機識別碼，再到 **My Instances → Release → Stop & Release**。到 **Released** 確認狀態為 **Terminated**，記錄結束時間與扣點。

需要保留環境時再評估 Snapshot。自 2026-12-01 起，官方公告 Snapshot 和 Image 每 GB 每小時 0.0001 Credits，從建立成功到刪除計費。40 GB 留 7 天約 0.672 Credits。快照可能包含登入資訊，先檢查內容。快照完成後若沒有選自動釋放，主機可能回到 Running。DataDrive 費率另查團隊方案。

### 常見狀況

| 症狀 | 先檢查 |
|---|---|
| 找不到課程映像檔 | 確認 Team、區域、GPU 與 Virtual Machine 篩選。不要先租相似映像檔碰運氣。 |
| SSH 能連但 Docker 無法運作 | 查看 `whoami`、`docker info` 和 VM 類型。請管理者確認權限，勿放寬 Docker socket 權限。 |
| 模擬器沒有畫面 | 無視窗模式本來就不顯示。GUI 請查 VNC、容器內的 `echo "$DISPLAY"`、`/home/glows/.Xauthority` 掛載及 GPU 對應的 Make 目標。 |
| 中斷 SSH 後找不到工作 | 長作業開始前可在 VM 主機用 `tmux new -s entry`，重連後用 `tmux attach -t entry`。tmux 無法保留已釋放的主機。 |

### 組員回報範本

> 操作者／時段（臺灣時間）＿＿，主機與 GPU ＿＿，Git 提交＿＿。本次目的＿＿，結果及錯誤＿＿，嘗試／保存筆數＿＿，備份位置與驗證方式＿＿，實扣／剩餘 Credits ＿＿，主機狀態＿＿，下一步與負責人＿＿。

## 查閱來源

- [課程 GlowsAI Walkthrough](https://docs.google.com/presentation/d/1xPHm3gNNvLbX7aOWnY_xW5dfVLEa9XiBuskMbRsgxI8/edit?usp=sharing) 第 3–12、17–18 張。
- 專案 [環境安裝](getting_started.md)、[Makefile](../Makefile)、[示範生成程式](../scripts/datagen/generate.py)、[訓練](lerobot_training.md)、[評估](rollout.md)。
- Glows.ai [建立主機](https://docs.glows.ai/docs/create-new)、[連線及釋放](https://docs.glows.ai/docs/my-instance)、[資料保存](https://docs.glows.ai/docs/faqs)、[GPU 價格](https://glows.ai/gpu-pricing)、[快照費率](https://docs.glows.ai/docs/snapshots)。
