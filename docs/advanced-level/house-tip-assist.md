# 紅頂只差一點時，可以在撤離前再推一次嗎

[主實驗](house-side-recovery.md)的 9321 第 75 題只轉到約 30° 就倒回。第 270 步的[前視估計](house-turn-observer.md)仍低於理想平衡角，指尖還在附近。這裡測的是小幅補推能否在原時間內完成任務。課程 §2.2、§6.4 的原創任務由本組設計，以下觸發門檻與時間均是實驗選擇，原成功判定和物理設定不變。

## 完整批次實測

**任務完成，補推效果仍未驗證。** 在 GlowsAI RTX 4090 用同一個 9321 批次跑完 24 題。23 題在第 270 步已越過平衡角，另 1 題經二次起推，不適用。實際補推 **0/24**。只記錄此輪的任務結果，不將成績差異歸功於補推，也不回填主表。

| 本組實測，固定 24 題 | 承重完成 | 原含線速判定 | 第 75 題 |
|---|---:|---:|---|
| 修正版對照 `f21repeat` | 23/24 | 22/24 | 翻回原位 |
| 啟用補推判斷 `assist21` | 24/24 | 22/24 | 在補推判斷前已翻正 |

- [逐題配對表](evidence/tip-paired-9321.csv)每題各一列對照與試驗。21 對起始狀態相同，18 對連前 270 步的命令與記錄的物理量都相同。起步與第 270 步的前視影像均無一對逐像素相同。試驗組第 69、74 題承重達標，紅頂峰速為 17.195、16.495 mm/s，未通過原判定。原八題在此輪承重 8/8，含線速為 6/8。
- [第 75 題的四次執行](evidence/tip-case-75.csv)中，無補推的單題對照也成功。原兩次全批未翻正，這次全批則在第 269 步已翻正。與 `f21repeat` 相比，第一步實際命令已不同，紅頂位置在第 215 步開始不同，均早於介入時機。翻轉角為 90° 減紅頂傾角，接觸取兩指對紅頂的力向量範數最大值。未來若要判定補推效果，須先重現失敗、確認介入前配對一致並實際觸發。

## 判斷與動作

[獨立差異檔](evidence/tip-assist.patch)建立在 [#75 合併版](https://github.com/WildPig2077/physical-ai26-course-project/commit/c1f287be65fa239e8b51be8593d805abe028d99b)上。這項試驗使用 #74 修正版的抓放方式，未搭配[擴大抓取搜尋](house-bridge-search.md)。兩個試驗的成果不可相加。

1. 只處理一次起推後已進入撤離的回合。第 270 步用前視 RGB、起步時對兩物的視覺估計、相機校正、手臂與夾爪量測，檢查紅頂是否還差一小段。題號、接觸力、物件真值、後續成敗都不傳入控制決策。
2. 輪廓誤差需 ≤1.5 px，候選角度區間寬度 ≤15°。若已越過理想平衡角、指尖太高或夾爪未張開，保留原撤離動作。假設紅頂繞下緣轉動，估算補推需求須大於 0 且不超過 3 mm，指面距離估計的絕對值 ≤2 mm，屋頂與橋的保守估計間隙 ≥5 mm。
3. 估計量只決定是否介入。觸發時一律在 12 步內沿原推動方向多走 **3 mm**，再用 36 步平順接回原軌跡。只可能改第 271～317 步目標，第 318 步回到原目標，第 440 步仍按原流程決定是否抓放。若逆運動學、關節限位、速度或工具掃掠的桌面 24 mm、綠橋 5 mm 淨空檢查失敗，即維持原軌跡。幾何預估無法保證實際接觸。

## 第 270 步的離線回查

沿用當時的影像與關節量測，哪些情況會改動目標？[逐筆表](evidence/tip-assist-screen.csv)內每一列沿用原軌跡的結果，沒有執行新動作。**只有 2 筆符合短推條件，兩者來自同一個擺位、同一份物理軌跡**。因此不能用其餘 399 筆換算正確率，也不能據此估計補推後的成屋率。

| 分類 | CSV 的 reason | 筆數 | 原已扶正 | 原含線速判定通過 |
| --- | --- | ---: | ---: | ---: |
| 規劃拒絕，未起推 | `plan_rejected` | 23 | 0 | 0 |
| 起推前未對準 | `gate_blocked` | 9 | 0 | 0 |
| 使用二次起推流程 | `reposition` | 9 | 9 | 9 |
| 影像可見但角度有歧義 | `uncertain` | 11 | 11 | 10 |
| 估計已越過理想平衡角 | `over_balance` | 338 | 338 | 310 |
| 所需行程超過短推範圍 | `large_deficit` | 5 | 0 | 0 |
| 指尖高度已無法直接續推 | `out_of_reach` | 4 | 0 | 0 |
| 建議補推 | `small_deficit` | 2 | 0 | 0 |

22 批共有 401 筆，包含 96 種擺位與 301 種不同的軌跡檔雜湊。41 筆不適用單次起推判斷。其餘 360 筆中，有 9 筆的近似輪廓角度範圍為 45°～90°，2 筆為 50°～90°。這 11 筆的區間寬度為 45° 或 40°，均保留為無法判斷。剩餘 349 筆有 11 筆原先未能扶正。其中 9 筆因距離或指尖高度放棄補推，另外 2 筆建議介入。9323 的觀測資料已在設計補推條件前看過，這裡僅作開發回查。

兩筆建議介入為 `f21`、`f21repeat` 的 9321 第 75 題，其第 270 步前視像素雜湊不同，NPZ 雜湊相同。兩者皆估計翻動 28.75°，理想固定支邊下還差 2.00345 mm。當中七個正反序八題批次 `fr8`、`fup`、`or8`、`ra8`、`rb8`、`dfup`、`dbup` 共 56 筆，沒有建議介入，其中含不適用單次起推的紀錄。

## 欄位與驗算

- `seed` 和 `case` 合起來辨識擺位。`batch` 區分歷史執行版本或次序。這些代碼不傳給控制器。
- `applied=1` 表示重新計算後會改動名義目標第 271～317 步。`estimate_deg` 為翻轉角。`low_deg`、`high_deg` 為 5° 網格內近似解範圍，僅供顯示估計歧義。`need_mm` 只在進行行程估算時填值。空值表示未計算。
- `original_righted` 是原第 411～440 步的扶正結果。`original_strict` 沿用原嚴格成屋結果，包含線速門檻。兩者都不參與是否補推的判斷。
- `rgb270_sha256` 對應解碼後的前視 RGB 位元組。360 筆經判斷的紀錄會重新解碼，另外 41 筆不適用的紀錄沿用核驗過的原摘要。這 41 張圖另行解碼核對，均相同。`trace_sha256` 核對原始 NPZ。CSV 使用 LF 時的 SHA-256 為 `7a0b2c7d137b3ecb68a359ff41ff4fe91fa7cd8817051e10495394762a10a9c7`。

[驗算程式](../../scripts/analysis/house_tip_screen.py)可在不安裝模擬器或第三方套件的情況下核對 CSV、批次與介入分組。

```bash
python -I -B -S scripts/analysis/house_tip_screen.py --check docs/advanced-level/evidence/tip-assist-screen.csv
```

## 在獨立目錄重現

從包含本頁的乾淨版本開出 #75 副本，使用 Bash 執行。程式來源雜湊包含原始結尾空行，請保留 LF。僅事後稽核程式在未指定 `--tip-assist` 時維持舊版呼叫介面，以相容既有檢查。補推、觀測和模擬執行程式均與雲端版本逐位元相同。差異檔新增 6 項合成測試，與相關檢查共 174 項通過。

```bash
set -e
root="$PWD"
build="$root/../side-tip-pilot"
git -c core.autocrlf=false worktree add --detach "$build" c1f287be65fa239e8b51be8593d805abe028d99b
cd "$build"
patch="$root/docs/advanced-level/evidence/tip-assist.patch"
git -c core.autocrlf=false -c core.whitespace=-blank-at-eof apply --check "$patch"
git -c core.autocrlf=false -c core.whitespace=-blank-at-eof apply "$patch"
cp "$root/scripts/analysis/house_tip_screen.py" scripts/analysis/
python -B -m pytest -q -p no:cacheprovider tests/test_house_tip_assist.py
```

若能存取組內原始資料，可接著用下方指令重算離線回查，並以 [v4 模型](house-visual-il.md)重新啟動獨立模擬。兩者互不相依。前者需要原本 22 批資料，後者需要 Isaac Sim 5.1.0 和模型。所有輸出使用新路徑。

```bash
python -B -m scripts.analysis.house_tip_screen --root "$root/outputs/advanced/improve/side8/cloud" --out replayed-tip-assist-screen.csv

out="$root/outputs/advanced/assist-9321"
args=(--kind vision --pilot-seed 9321 --model-dir "$root/model" --raise-mm 3 --gate-trim --recovery --refined-handoff --tip-assist)
python -B -m scripts.diagnostics.house_righting.rollout "${args[@]}" --out-dir "$out" --headless --enable_cameras --device cuda:0
python -B -m scripts.diagnostics.house_righting.audit "$out" "${args[@]}" --out "$out-audit.csv"
```

原對照以乾淨的 #75 副本和另一個輸出路徑執行相同指令，移除 `--tip-assist`。兩次都用預設順序第 56～79 題。首圖渲染、起步和物理接觸可能不同，回讀需核對實際觀測與命令。
