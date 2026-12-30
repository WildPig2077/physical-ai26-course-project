# 從組內 Hugging Face 取得示範與模型

**英文期末報告**　[GitHub 組內版](report/report.pdf) · [Hugging Face 同一份 PDF](https://huggingface.co/physical-ai26-course-project/physical-ai26-course-project/blob/430fc24eff28acf8275096ca1f97c526d019c42c/docs/report/report.pdf) · [報告重建說明](report/README.md)

[回首頁](../README.md) · [Entry 訓練與推論](../scripts/blockil/README.md) · [Advanced 重現清單](advanced-level/reproducibility-checklist.md) · [保留集](advanced-level/house-heldout-v4.md)

課程 §6.4、§7.2 要求提供程式、示範與最佳權重的連結。大型檔案放在 Hugging Face。**本組均採私有存取**，需先取得 GitHub 和 Hugging Face 的讀取權限。取得授權才可開啟的連結，無法滿足 §6.4 的匿名公開存取條件。

[給閱卷者的重現步驟](../REPRODUCE.md) · [Hugging Face 資料集總表](https://huggingface.co/datasets/physical-ai26-course-project/1228-manual-collection)

## 每個數字對應哪一份資料

| 本組實驗 | LeRobot v3 根目錄 | 回合與列數 | 模型檔與 SHA-256 前 12 碼 |
|---|---|---:|---|
| Entry 積木入盒 | [teacher-v1](https://huggingface.co/datasets/physical-ai26-course-project/1228-manual-collection/tree/8ac3a175b52210c0eeb30a0faf1e630b00a16815/project-data/entry/teacher-v1) | 10 回合，16,150 列 | [BlockIL v1](https://huggingface.co/physical-ai26-course-project/physical-ai26-course-project/blob/76f12a152bd3bd18f5e2fc8ddd4520ba86a5ffcd/checkpoints/entry/blockil-v1/model.npz) · `312dd386ec6e` |
| Entry 擴充對照 | [teacher-v2](https://huggingface.co/datasets/physical-ai26-course-project/1228-manual-collection/tree/8ac3a175b52210c0eeb30a0faf1e630b00a16815/project-data/entry/teacher-v2) | 24 回合，38,760 列，含上列 10 回合 | 以 v1 為選定模型 |
| Entry 固定開發集 | [teacher-dev2](https://huggingface.co/datasets/physical-ai26-course-project/1228-manual-collection/tree/8ac3a175b52210c0eeb30a0faf1e630b00a16815/project-data/entry/teacher-dev2) | 2 回合，3,230 列 | 兩版共用的離線動作誤差驗證，均未用於擬合或 50 題公開設定 |
| Entry 鍵盤操作 ACT 診斷 | [原始手動集](https://huggingface.co/datasets/physical-ai26-course-project/1228-manual-collection/tree/20b13d10aa7933e6c51c2648223baee71d8e2476) | 原庫 11 回合，報告第 4 頁的鍵盤 ACT 使用 0–9 | 不納入 BlockIL 訓練 |
| Advanced 直立保留與側倒開發 | [house_assembly_iter1](https://huggingface.co/datasets/physical-ai26-course-project/1228-manual-collection/tree/8ac3a175b52210c0eeb30a0faf1e630b00a16815/project-data/advanced/house_assembly_iter1) | 55 回合，42,625 列 | [VisualIL v4](https://huggingface.co/physical-ai26-course-project/physical-ai26-course-project/blob/76f12a152bd3bd18f5e2fc8ddd4520ba86a5ffcd/checkpoints/advanced/visual-il-v4-55/model.npz) · `db42e1aff668` |
| Advanced 重建與側倒開發 | [house_assembly_batch08_20261230](https://huggingface.co/datasets/physical-ai26-course-project/1228-manual-collection/tree/8ac3a175b52210c0eeb30a0faf1e630b00a16815/project-data/advanced/house_assembly_batch08_20261230) | 7 回合，5,425 列 | [獨立擬合的 VisualIL v4](https://huggingface.co/physical-ai26-course-project/physical-ai26-course-project/blob/76f12a152bd3bd18f5e2fc8ddd4520ba86a5ffcd/checkpoints/advanced/visual-il-v4-7/model.npz) · `8437a65b151e` |

**Entry 示範怎麼計數。** 10 筆 v1 都在 24 筆 v2 內，另有兩筆只用來算離線誤差，共 26 筆自訂教師示範。手動操作另有 11 筆，合計 37 筆。開發集從原錄製的第 8、9 回合（起算為 0）重編為 0、1。比對 3,230 列八維動作與狀態、兩台相機共 6,460 張 RGB，影像未重編碼。用切分後的資料重算兩版共 38 筆誤差，結果與用原始資料計算的 CSV 逐位元相同。[來源對照](https://huggingface.co/datasets/physical-ai26-course-project/1228-manual-collection/blob/8ac3a175b52210c0eeb30a0faf1e630b00a16815/project-data/entry/teacher-dev2.parents.json) · [逐欄與影像驗證](https://huggingface.co/datasets/physical-ai26-course-project/1228-manual-collection/blob/8ac3a175b52210c0eeb30a0faf1e630b00a16815/project-data/entry/teacher-dev2.verified.json)。驗證分割為 `validation`，不應合回訓練。每列動作前的關節觀測與動作後的積木位置有一步時差。

兩份 Advanced 模型的示範、擬合程式版本不同。四個控制版本在同一份模型內配對。不能把兩模型表現的差異完全歸因於示範數量，也不能將不同控制版的成功數加總。

## 下載與核對

本組另建資料集分支 `project-delivery-v1`，不變更原手動集的 `main`。從已登入的環境用下列指令下載至新目錄，授權資訊請勿寫入指令或提交。程式只需 `huggingface_hub` 和 Python 3.11 以上。下列版本保有原四套訓練資料，另含兩筆開發集及其驗證紀錄。未計原始手動集，約需 730 MB。

```python
import hashlib
from pathlib import Path
from huggingface_hub import snapshot_download

team = "physical-ai26-course-project"
for repo, kind, revision, folder in [
    (team + "/1228-manual-collection", "dataset", "8ac3a175b52210c0eeb30a0faf1e630b00a16815", "project-data"),
    (team + "/" + team, "model", "76f12a152bd3bd18f5e2fc8ddd4520ba86a5ffcd", "checkpoints"),
]:
    root = Path(snapshot_download(
        repo_id=repo, repo_type=kind, revision=revision,
        allow_patterns=[folder + "/*"], local_dir="outputs/reproduction/" + kind,
    )) / folder
    for line in (root / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        expected, name = line.split("  ", 1)
        with (root / name).open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != expected:
                raise ValueError(name)
    print(root, "verified")
```

模型資料夾位於 `outputs/reproduction/model/checkpoints`，訓練資料夾在 `outputs/reproduction/dataset/project-data`。Entry 使用本組的 NumPy 載入器。Advanced 的直立評測需給定包含 `model.npz` 的資料夾。側倒時的扶正與抓取選項由程式及命令列指定，權重本身只描述學生。使用七筆版做側倒重播時需提供完整的 `--model-sha256`，避免誤讀預設的 55 筆版。

**參考軌跡。** 新版清單另含 [教師參考檔](https://huggingface.co/datasets/physical-ai26-course-project/1228-manual-collection/blob/8ac3a175b52210c0eeb30a0faf1e630b00a16815/project-data/entry/teacher-reference/reference.npz)，其中有 1,615 步命令、初始姿態和機械臂參數。此檔供重新計算教師命令，不加入示範分母。SHA-256 為 `e709b24cbb75d46a89ed16ea4df02c7fc0a072c39fbcf6cfdeda683b7bfdaf38`，已從私有庫下載比對。

**原始交付的核對範圍（加入參考檔前，資料集版本 `f3971053`）。** 四套訓練資料和一套固定開發資料均核對兩視角幀數、資料列數、回合索引與訓練使用檔案的雜湊。在空目錄執行上述下載指令，重新取得資料集 141 檔（725,425,930 bytes）與模型 8 檔（749,631 bytes），兩個目錄各含一份清單。147 個內容檔逐一通過 SHA-256，兩份清單與上傳前原件逐位元相同。加入參考檔後，下載範例會驗證資料集 141 個內容檔與模型 7 個內容檔。使用這次下載的三套 Entry 資料重算兩版 BlockIL 的 38 筆逐回合誤差，產出的 CSV 也與報告附表逐位元相同。數值相同的重擬合模型仍可能因 Python 或 NumPy 版本、浮點計算及壓縮方式而產生不同檔案。重播需用上表原檔。
