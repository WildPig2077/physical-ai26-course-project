# Windows 模擬環境基準對齊紀錄

本次以 `requirements-sim.txt` 和 `scripts/install_sim_host.sh` 為來源，沒有修改原始清單。

- 原清單 SHA-256：`3e05f738c6eb2358fc52069af842e6665856cfdd9d0b8ff76cbf4e199802cabe`。
- 保留 260 項需求的原始版本／Git commit；38 項排除逐項記於 platform-policy.json。
- 補充 5 項：Windows 終端／鎖定／readline、wheel 建置工具、原 freeze 漏列的 docopt。
- 與 WSL 一樣使用 --no-deps，另外以 --no-build-isolation 安裝同樣七個 editable 原始碼套件。
- 不刪除已有的資料、權重、使用者另裝的套件或 Conda 環境。

## 已完成驗證

- 原生 Windows 固定清單安裝完成；核對 265 項需求與七個 editable 套件通過。
- h5py 3.16.0、ml-dtypes 0.5.4、NumPy 1.26.0 已納入原始版本清單，不再依錯誤逐一補包。
- teleop.py 與 generate.py 對 WSL 原檔 SHA-256 一致。
- 三項產生器測試通過：每項來源需求必須保留或明列排除，不能靜默遺漏／升版；失效的排除規則會報錯。
- PowerShell 腳本語法檢查通過。

## 原清單的套件宣告衝突

檢查器會明列以下七項衝突。這些版本皆來自原 freeze，保留不等於宣稱所有平台皆相容。

- FastAPI／Starlette。
- Isaac Sim core／packaging。
- Isaac Sim kernel／Click、typing-extensions、psutil。
- LeRobot／DeepDiff。
- Rerun／NumPy。

缺少必要套件、版本偏離 freeze 或新的非基準衝突仍會失敗。

## 啟動與錄製

本機 Vulkan 啟動測試在 renderer 初始化時發生原生 access violation，未到達任務建立。
另以相同環境、僅增加 `--kit_args=--/app/vulkan=false` 測試 DirectX 12。
DirectX 12 測試已完成 Isaac Lab、任務註冊與 simulator 載入，並到達疊杯設定解析。
測試未輸出場景 reset／render 的通過標記，因此不列為完整場景通過。
完整 GUI 鍵盤操作、State Machine 和 episode 寫入回讀尚未驗證。
不能把套件安裝／版本核對通過當成完整實驗已通過。
