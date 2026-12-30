# Advanced 本機輸出封存（2026-12-30）

依使用者要求公開原本僅在本機的 `local-rebuild/` 輸出。這是當時工作目錄的完整快照，包含成功、失敗、中斷執行、示範、模型、圖片、原始日誌與 Windows 啟動器。啟動器與日誌中的路徑是原機器環境，換機時須調整。

## 內容與來源

- [當時逐段進度](local-rebuild/PROGRESS.md)保留原文，內含歷史待辦與「尚未提交」敘述，應配合日期及後續提交判讀。
- [PR #78](https://github.com/WildPig2077/physical-ai26-course-project/pull/78)：七筆新示範、回讀重播、新 VisualIL v4 與直立開發集。
- [PR #79](https://github.com/WildPig2077/physical-ai26-course-project/pull/79)：抓取候選、9322 高度對照及完整重跑。相關工作目錄與提交版本見各批原始紀錄。
- [逐檔清單](UPLOAD-MANIFEST.json)：961 個原始檔案的相對路徑、位元組數及 SHA-256。這是封存完整性檢查，不代表所有回合均通過實驗驗收。

## Git 與大型檔案

941 個原始檔案直接保存在本目錄。20 個 `local-rebuild/dev-v4-20/epNNN_rgb.npz` 各 680,312,038 bytes，超過一般 Git 的 GitHub 單檔限制，因此以 Zstandard 無損壓縮副本保存於 [GitHub Release](https://github.com/WildPig2077/physical-ai26-course-project/releases/tag/advanced-local-rebuild-20261230)。原始本機檔案未改寫。清單同時記錄原始檔與壓縮檔的校驗碼。

安裝 `gh` 與 `zstd` 後，從儲存庫根目錄下載並還原：

```bash
gh release download advanced-local-rebuild-20261230 \
  --repo WildPig2077/physical-ai26-course-project \
  --pattern '*.npz.zst' --pattern SHA256SUMS --dir /tmp/advanced-rgb
(cd /tmp/advanced-rgb && sha256sum -c SHA256SUMS)
for archive in /tmp/advanced-rgb/*.npz.zst; do
  zstd -d "$archive" -o "outputs/advanced/local-rebuild/dev-v4-20/$(basename "$archive" .zst)"
done
python outputs/advanced/verify_upload.py
```

`verify_upload.py` 檢查全部 961 個原始檔案。若只檢查 Git 內的 941 個，使用 `--git-only`。壓縮副本解開後應與原始 NPZ 逐位元組相同，可沿用原先稽核指令。模型與示範的重新驗收仍須使用對應程式分支、模擬器及原始設定；本次僅封存，未重跑實驗或更新成績。
