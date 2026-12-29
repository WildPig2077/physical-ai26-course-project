# 扶正後為何沒有抓起屋頂

[四批完整實測](house-side-recovery.md)中有兩題已扶正，控制器卻沒嘗試夾取。兩題的第一次接近規劃都因手指離橋太近而被拒絕。**兩題都在後續定向實測完成，但需要不同改動。** 沿用原有 64 組候選，9323 第 62 題成功成屋，9322 第 70 題仍被拒絕。第 70 題另試降低夾爪，先是抓空，後來[提前四步閉爪](#同一個降爪抓姿閉爪提早四步)才成功。兩題均在看過原結果後選出，原本 96 題的分數保持不變。

## 哪裡提早停止了

課程 §2.2、§6.4 要求實作與評估原創任務。以下搜尋順序、接近間隙和早停規則均為本組設定。這次只改抓取規劃，不動扶正動作、物理參數、v4 權重、八維介面、時間上限或成功判定。

1. 在第 440 步已完成扶正時，[原本的抓取檢查](../../scripts/diagnostics/house_righting/grasp_guard.py)先試張爪接近，再試預收爪。若這輪已無可行解，[後續規劃](../../scripts/diagnostics/house_righting/grasp_dwell.py)會立即回傳失敗，未進一步檢查偏移、預收時機和指距變化的組合。
2. [實驗差異檔](evidence/bridge-search.patch)只在修正版開關已開、原腕姿分支存在、兩物皆可觀測、唯一拒絕原因為 `approach_bridge_gap` 且初始間隙有限並小於 5 mm 時，允許繼續原有搜尋。其他拒絕仍有效。中途換腕姿、超出關節限制或檢查不通過時，不執行該候選。
3. 最多 64 組。全開爪沿脊兩向各試 2、4、…、16 mm，共 16 組。預收爪兩向各試 8、10、…、18 mm，配合四種開合時序，共 48 組。名義掃掠間隙須離橋 ≥5.5 mm，接近時離屋頂與桌面各 ≥5 mm。採第一個滿足條件的候選，全部失敗時保留拒絕。這是幾何預測，實際接觸另查。
4. 用[原 96 題的畫面和關節狀態離線重算](evidence/bridge-search-plans.csv)。5 題沒有交接，91 題曾嘗試規劃。原可執行的 89 筆名義計畫均與先前一致，套回原回合放置與放手決策後，89 份 775 × 8 計畫也逐值一致。舊輸入僅 62 號出現新候選。這是計畫對照，不能當成 89 筆模擬重跑。

## Isaac Sim 獨立重跑

每個擺位各啟動兩次，使用 GlowsAI RTX 4090、Isaac Sim 5.1.0、60 Hz 物理與 30 Hz 雙相機。每對都核對了預備步、初始狀態、前 440 步動作和物理紀錄、起步及交接估計，對應值一致。各對共同留存的 12 張影像都沒有逐像素相同。新輸入與原 96 題的首圖可能不同，勿混用兩次的名義間隙。

| 本組定向重驗與逐題紀錄 | 未擴大搜尋，初始名義間隙 mm | 本次重驗符合的候選 | 未擴大搜尋 | 擴大搜尋 |
|---|---:|---:|---|---|
| [9323 第 62 題](evidence/bridge-search-9323-62.csv) | −5.197 | 4/64 | 第 440 步拒絕 | 第 1,178 步完成，原判定通過 |
| [9322 第 70 題](evidence/bridge-search-9322-70.csv) | −12.892 | 0/64 | 第 440 步拒絕 | 第 440 步拒絕 |

- **第 62 題。** 先沿屋脊移 −18 mm，抓放序列從零起算的第 205 列開始預收爪，每段維持 3 步，共 4 次切換。預估離橋、屋頂、桌面各 5.735、8.594、15.872 mm。指尖與紅頂首次、末次正力在第 656、1,081 步，屋頂首次接觸橋面為第 1,083 步。末 30 步持續承重且手臂離開，紅頂與綠橋線速峰值各 6.623、0.943 mm/s。抓放階段未見預定閉爪前碰頂、抬升或轉向時紅頂碰橋，沒有觸發力警報。另有 35 步的桌面接觸清單非空但量到的法向力為零。
- **第 70 題。** 所有候選中最大的名義橋距只有 4.191 mm。未發出後段命令，沒有實際碰橋的證據。負間隙表示名義幾何沒有足夠的分離距離。
- **回讀欄位。** `ctrl` 為 #74 修正版，`gap` 為同程式套用實驗差異檔。`planned` 表示嘗試規劃，`executed` 才表示執行抓放。兩組中三次未執行，後段觀察欄位留空。末速有值時取該次執行末 30 步，未抓取者的低速不代表已放置。`controller_sha256` 指本次唯一修改的控制檔 `grasp_dwell.py`，兩版完整來源清單另依各自的 `trial.json` 驗證。

### 4/64 和 0/64 怎麼算

線上執行在首個可行候選就停止。表格另用[完整枚舉程式](../../scripts/analysis/house_bridge_candidates.py)，從兩次未擴大搜尋的原始封包取出第 440 步關節狀態、視覺估計和原本選定的腕姿，對同一份輸入離線檢查每組候選。[128 筆資料](evidence/approach-candidates.csv)中，第 62 題首次合格是第 57 組，另 3 組只有在離線時核算。第 70 題的 4.191 mm 也是這次枚舉的最大值。這些數字不能當成另外 128 回合實測。

## 重現這項獨立實驗

在專案根目錄以 Bash 執行。保留原工作目錄，建立兩份獨立程式副本。下例取 [#74 合併版本](https://github.com/WildPig2077/physical-ai26-course-project/commit/550aaf4c9a745050f4368373f79a3f7e6aeb4061)作為兩版共同基底。環境和模型見[重現清單](reproducibility-checklist.md)。將原凍結模型放在根目錄下的 `model/model.npz`，使用尚未存在的輸出路徑。

```bash
set -e
root="$PWD"
base=550aaf4c9a745050f4368373f79a3f7e6aeb4061
patch="$root/docs/advanced-level/evidence/bridge-search.patch"
for variant in ctrl gap; do
  folder="$root/../side-search-$variant"
  git -c core.autocrlf=false worktree add --detach "$folder" "$base"
  (
    cd "$folder"
    if [ "$variant" = gap ]; then
      git -c core.autocrlf=false apply --check "$patch"
      git -c core.autocrlf=false apply "$patch"
      python -B -m pytest -q -p no:cacheprovider tests/test_house_bridge_search.py
    fi
    for pair in 9323-62 9322-70; do
      seed=${pair%-*}
      index=${pair#*-}
      out="$root/outputs/advanced/bridge-search/$variant-$pair"
      args=(--pilot-seed "$seed" --kind vision --raise-mm 3 --gate-trim --recovery --refined-handoff --model-dir "$root/model")
      python -B -m scripts.diagnostics.house_righting.rollout "${args[@]}" --indices "$index" --out-dir "$out" --headless --enable_cameras --device cuda:0
      python -B -m scripts.diagnostics.house_righting.audit "$out" "${args[@]}" --out "$out-audit.csv"
    done
  )
done

# 回到含離線程式的專案根目錄，保留原版控制器
python -B -m scripts.analysis.house_bridge_candidates \
  --weights "$root/model/model.npz" \
  --out "$root/outputs/advanced/bridge-search/approach-candidates.csv" \
  "$root/outputs/advanced/bridge-search/ctrl-9323-62" \
  "$root/outputs/advanced/bridge-search/ctrl-9322-70"
```

兩版在各自的程式目錄回讀，避免用新搜尋重建原來拒絕的命令。差異檔附 14 項測試，含不合條件時維持拒絕、三種淨空不足、腕姿變更、候選被拒與只採首個合格解。用本頁末段清單中的橋距、抓取、交接與接觸測試，先排除兩份尚未套用的 `test_house_ridge_*`，共 54 項通過。再套用降爪版後通過 97 項，最後加上提前閉爪版共 109 項。

## 沿脊外移，再把夾爪放低

**9322 第 70 題的第一個追加試驗仍失敗。** 原 64 組都被拒後，[診斷版](evidence/ridge-lower.patch)順著屋頂斜面，沿脊往遠離橋的一側依序試 18.5、19.0、19.5 mm，同時在抓放軌跡下降 0.5、1.0、1.5 mm。只取第一個通過原有規劃、腕姿、速限與淨空檢查的候選。原高度曲線的時間和 v4 權重不變。只在前述單一拒絕原因下啟用。

- [舊回合回讀](evidence/ridge-replay-90.csv)包含原可執行 89 筆和另跑的第 62 題 1 筆。從交接影像、關節狀態與後段回授重建，90 筆完整 775 × 8 命令及實際執行的後綴都逐值相同，沒有觸發降爪。這些是離線查核。
- [新跑的一回合](evidence/ridge-lower-9322-70.csv)與原拒絕對照的預備步、前 440 步命令、兩件姿態、手臂關節與接觸及第 440 步視覺估計相同。共存的 12 張影像無一完全相同。本次採 −19.5 mm、下降 1.5 mm，規劃時距橋 5.841 mm、距屋頂 21.779 mm、距桌面 14.371 mm。
- 第 656 步開始閉合，左右指在 661、662 步開始碰頂。右指最後一次量到正力在第 678 步，兩指於 679～1,080 步互碰，共 402 步，峰值 0.194 N。紅頂在預定夾持期間最高只上升 1.27 mm，第 690 步相對交接位置水平移動 16.00 mm，沒有放上橋。原線上警報為零，事後逐對接觸查核仍抓到兩指互碰。此例說明規劃淨空不保證夾持穩定，排除於成功示範之外。

### 重現降爪診斷

在乾淨的 #74 副本依序套用 `bridge-search.patch`、`ridge-lower.patch`。若接續上方的 `gap` 副本，請只再套用第二份。執行 `python -B -m pytest -q -p no:cacheprovider tests/test_house_ridge_lower.py` 可檢查新增的 43 項測試。沿用前述模擬與稽核指令，固定 `--pilot-seed 9322` 與模擬端 `--indices 70`，用新的輸出目錄。兩份差異檔都未啟用為預設控制器。

## 同一個降爪抓姿，閉爪提早四步

**第 70 題這次放穩，原判定也通過。** 這是看到前次夾空後的定向試驗，沒有在 96 題主表加分。兩個控制版本都先沿脊偏移 −19.5 mm、降爪 1.5 mm。[時機試驗版](evidence/ridge-preclose.patch)只在新增的降爪候選通過時，把持續閉爪提早 4 步（66.7 ms），再檢查一次接近間隙。若不合格，保留拒絕。其餘原可行候選不改。

| 本組固定實測，9322 第 70 題 | [原時機](evidence/ridge-lower-9322-70.csv) | [提前四步](evidence/ridge-preclose-9322-70.csv) |
|---|---:|---:|
| 開始閉爪，步 | 656 | 652 |
| 左、右指首次觸頂，步 | 661、662 | 656、658 |
| 左、右指最後觸頂，步 | 687、678 | 1,081、1,081 |
| 雙指互碰的步數 | 402 | 0 |
| 第 656～1,080 步紅頂相對交接時的最大升高，mm | 1.27 | 177.89 |
| 原判定與承重完成 | 兩者均失敗 | 兩者均於第 1,178 步完成 |

- **相同條件。** 原始權重、起步、預備步、物體估計及前 651 步的命令與所記錄的關節、物件姿態和接觸一致。共同保存的 16 張影像全有像素差異。七軸目標首次不同在第 1,069 步。此前只有第 652～655 步的夾爪命令不同，後段依各自的實際回授執行。
- **成功時的接觸。** 重新計算的名義橋、屋、桌間隙分別為 5.746、8.820、14.371 mm。第 658～1,081 步兩指皆持續對紅頂有正力，第 1,083 步紅頂開始接觸綠橋。終點前 30 步紅頂和綠橋線速峰值分別 1.909、1.029 mm/s。沒有觸發力警報，另有 52 步桌面接觸清單非空、量到正向力為零。單次成功無法證明不同初始觀測都能成功。
- **重現方式。** 在 #74 獨立副本依序套用 `bridge-search.patch`、`ridge-lower.patch`、`ridge-preclose.patch`。用同一份模型與第 70 題設定重跑並稽核。第三個差異檔附 12 個新測試，且同步更新降爪時機的 6 組雙向搜尋預期。用 `python -B -m pytest -q -p no:cacheprovider tests/test_house_ridge_lower.py tests/test_house_ridge_preclose.py tests/test_house_bridge_search.py tests/test_house_grasp_dwell.py tests/test_house_grasp_guard.py tests/test_house_refined_handoff.py tests/test_house_early_contacts.py` 可重跑 109 個相關測試。

## 換成同批四題會怎樣

兩版都用 GlowsAI RTX 4090、相同 v4 權重與名義擺位。對照組用 #74 修正版，試驗組依序套用本頁三份差異檔。兩組都另開 Isaac Sim，按題號遞增。每四題取兩個位置與偏航組合，每個組合測 ±90° 兩種倒向。這是看過原始結果後選出的開發題，兩個版本的同一題配對比較，不能當成新的泛化率。

| 本組額外複測與逐題資料 | 承重，對照 → 試驗 | 原判定，對照 → 試驗 | 首 440 步命令和所記錄的物理量都相同 |
|---|---:|---:|---:|
| [9322，68～71](evidence/bridge-paired-9322.csv) | 3/4 → 4/4 | 3/4 → 4/4 | 3/4 |
| [9323，60～63](evidence/bridge-paired-9323.csv) | 3/4 → 4/4 | 2/4 → 3/4 | 3/4 |

- 第 70 題對照在 440 步被拒，試驗組於 1,178 步成屋。兩條完整物理軌跡的雜湊分別與單跑對照和提前四步試驗相同，這是重現同一個成功案例。相反倒向的第 71 題兩版都成功，但第一步命令已不同。不能說四對都只更動了閉爪時機。
- 第 62 題的接近路線在本次輸入仍可用。原對照因距橋不足未抓取，試驗版選 −18 mm、預收起點 191、維持 2 步，並於 1,178 步完成。此時首圖、起步狀態和軌跡與先前單跑不同。查核發現第 643 步夾指對紅頂有 0.056 N 正力，早於第 654 步開始持續閉合。沒有觸發力警報。不能因此推論所有預收夾持都安全。第 63 題兩組也都通過，但起步狀態不同。
- 第 61 題兩版都承重，紅頂峰速分別為 17.090、15.443 mm/s，在終點前 30 步分別有 8、7 步超過門檻。原判定均逾時。同一個四題批次沒有額外的承重失敗。
- 以本頁的 Bash 指令使用完整的兩個程式副本。模擬端取 `--pilot-seed 9322 --indices 68 69 70 71` 或 `--pilot-seed 9323 --indices 60 61 62 63`，稽核端使用相同種子，整批讀取、不指定子集。各自通過 [audit.batch](../../scripts/diagnostics/house_righting/audit.py) 後，以 [recovery_compare.details](../../scripts/diagnostics/house_righting/recovery_compare.py) 核對影像、承重、接觸與命令。
- 表中 `role` 分為對照 `control` 和試驗 `trial`，一題各一列。`same_prefix_state` 核對從重設至第 440 步的關節角度與速度、物件位姿與線速度、接觸紀錄及逐對受力。`same_prefix_command` 比對前 440 步實際命令。共同執行範圍內的第一個相異動作記在 `first_changed_shared_action`，超出共同範圍的步數另列，缺測欄留空。
