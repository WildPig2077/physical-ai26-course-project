# 側倒扶正能否用在新的起始擺位

**實驗前的約定 · 2026-12-30（臺灣）**　課程 §2.2、§6.4 要求評估自訂任務與分析改進。下列新題、控制版本及比較方法由本組設定。舊的 96 題反覆用於開發，無法單獨證明改進能移轉。這一輪固定兩個版本與題目，檢查 G4 整套改動在新擺位的表現。兩版之間有多處差異，不能據此將改善全部歸功於指墊平移。

## 計分前先固定

- **模型與主機。** 使用 [55 筆示範的 VisualIL v4](../project-resources.md)，權重 SHA-256 開頭 `db42e1aff668`。兩版本、兩個種子各自從新程序啟動，使用同一台 GlowsAI L40S、Isaac Sim 5.1.0、60 Hz 物理與控制、30 Hz 雙相機。七筆模型另作開發評測。
- **題目。** 按[既有取樣程式](../../scripts/advanced/house_xy_yaw_pilot.py)續取種子 9324、9325，每個種子 12 組相對位置與方向，每組在紅頂的兩個三角端各側立一次，題號 56 至 79。每個版本共 48 題，實際有 24 個擺位家族。兩個倒向共用同一組 XY 和 yaw。這 24 個家族的隨機種子與 9317 至 9323 均無交集。保留[48 列輸入](evidence/side-transfer-inputs.csv)，SHA-256 為 `99cb373011b49829e8dc08a8fae1441d16f2edcb959970adca192b521652e3f4`。表內 XY 是幾何中心，單位公尺，角度單位度。
- **控制。** A 採用 [#78](https://github.com/WildPig2077/physical-ai26-course-project/commit/e3c20af80bba54a9c29dbac65a594bc957a1864b)。G4 以 [G2](https://github.com/WildPig2077/physical-ai26-course-project/commit/0c22865ef0bd82cc3a46d56cc3841fedda15958d) 加[指墊平移補丁](evidence/pad-slide58.patch)。在兩份獨立目錄各套用一次[種子補丁](evidence/side-transfer-seeds.patch)，只新增兩個可選的種子。核對兩邊的 39 和 43 個來源項目，僅 `rollout.py` 的種子清單有變。A 與 G4 的新入口檔 SHA-256 開頭分別為 `d3e0f89be1fe` 與 `44cfa02c7cb7`。不因結果調整權重、規劃、接觸或判定。
- **成敗。** 並列[承重完成及原判定](house-side-recovery.md#側倒扶正後能否蓋好小房子)，原判定包含線速嚴格低於 15 mm/s。保留未交接、規劃拒絕、逾時與非預期接觸。若有任何一題未通過完整性稽核，表明原因，該批不作通過驗收的比較。不得事後換題、選較成功的一次或補拼兩批。
- **比較。** 每題以種子、家族、題號與順序配對，分列兩版都通過、新增、退步和都未通過。另查起步、動作及影像是否逐值相同。逐題列出碰桌和只差速度的結果。計時只對各版成功回合報告，明列分母。本組另做的轉移檢查與 96 題開發、30 題直立保留集、課程評測均分開。

## 重跑

在 A 及 G4 各自的目錄以模擬器 Python 執行下列命令。令 `$MODEL` 為含有 55 筆模型的目錄、`$RUN` 為全新的輸出目錄、`$SEED` 為 9324 或 9325。按原順序跑完一批。兩版都不額外降爪。

```bash
python -B -m scripts.diagnostics.house_righting.rollout \
  --model-dir "$MODEL" --out-dir "$RUN" --kind vision --pilot-seed "$SEED" \
  --raise-mm 3 --gate-trim --recovery --refined-handoff \
  --headless --enable_cameras --device cuda:0
```

只有 G4 追加 `--ridge-extra-drop-mm 0 --retry-ridge --pixel-margin --early-lift --ridge-reseat --ridge-track`。兩邊的原始輸出須各自按執行時的程式版本驗證，再做配對。

## 回讀

先依 [`84fb202` 的輸入清單](https://github.com/WildPig2077/physical-ai26-course-project/commit/84fb20285e4594f1d6858edc16a4fedcebb18477)確認這兩批使用的種子與題序。下列工具從原物理軌跡重新計算，需 A 及 G4 兩份已套用種子補丁的可信來源目錄。變數 `$RAW` 下的 `xa24` 與 `xa25` 放 A 兩批原始輸出，`xt24` 與 `xt25` 放 G4 兩批。輸出檔必須為新檔。

```bash
python -B -m scripts.analysis.house_grasp_pairs --transfer-check \
  --control-code ../advanced-transfer-a --candidate-code ../advanced-transfer-t \
  --model-dir "$MODEL" --pilot-seed 9324 9325 \
  --control "$RAW/xa24" "$RAW/xa25" --candidate "$RAW/xt24" "$RAW/xt25" \
  --retry-ridge --pixel-margin --tracked-push \
  --out "$RAW/transfer55-a-g4-9324-9325.csv"
```

[配對工具](../../scripts/analysis/house_grasp_pairs.py)核對兩套來源、權重、預存輸入檔、家族、題號、步數、命令、排程影像與接觸。選用 `--transfer-check` 時不允許混用開發種子、缺題或重排。原始錄製保留在組內。
