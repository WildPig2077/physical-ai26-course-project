# T004｜紀錄規則文件驗證

**範圍。** 以 `origin/main` 的 `f739c4e` 為基準，檢查 [每次嘗試的紀錄規則](attempt-record-contract.md)。課程依據為《Robot Learning from Evaluation Feedback》§2.1、§5.3–5.4、§5.7–5.8、§6.4；本次驗證本組文件的完整性與語意，未產生模擬實測結果。

| 檢查項（本組文件驗證） | 結果／證據 | 尚未驗證與下一步 |
|---|---|---|
| 相對連結、表格欄數、程式區塊與必要欄位 | 下方 Python 靜態檢查通過 | 不驗證遠端連結內容或檔案實際讀回能力 |
| 改動範圍與空白 | `git diff --check` 通過；相對基底只含兩份 T004 Markdown | 未執行程式回歸，因本次沒有程式變更 |
| 識別與資料去向 | 人工核對：run/round/env 唯一鍵、實驗名稱、判成功／寫入／採用分欄、來源索引對照 | T007–T014 才驗實際唯一性、寫入與回讀 |
| 三顆進度與失敗回看 | 人工核對：每顆結尾狀態、階段、異常開始步、事實／預期／原因假設、軌跡／影片片段引用 | 820 步為非實測試填例；沒有實際影片或軌跡，不宣稱能播放 |
| 與既有規劃對齊 | 對照 T003 PR #31 審查修訂 `7aacf8d`、T005 PR #30 `1ed4308` 及 #18；以 T005 第 1、2、5、7 節核對場景、續錄、初態及計數語意 | 兩個 PR 查閱時仍待審；T006 及雙方共同確認待完成 |
| 討論後的工作邊界 | 只定義應留資料；使用既有 attempts.csv、scenes.jsonl 與外部證據引用 | 自動追蹤、播放、自動異常偵測與量測算法均未實作；未要求事件日誌或恢復系統 |

## T005 案例對照（文件驗證，非實測）

| 對照來源 | T004 核對結果 | 後續實測 |
|---|---|---|
| T005 第 1、5 節，自主位置泛化 | 批次共用底座與牆體證據由 `manifest_ref` 回查。平行環境局部配置不同時以 `env_id` 對到差異。逐次 reset 證據涵蓋積木速度、手臂與夾爪初態、盒子位姿 | T018 核對後牆與接觸；T040 核對資料來源與步號 |
| T005 第 7 節，限時達標後停止或入盒後滑出 | 首次成功照記；結束原因、錄製結尾判定及逐顆結尾狀態各有欄位。同一步達標與逾時採成功優先。複核整體判定可定位同一步盒位姿與三顆根節點，或盒內局部座標 | T040 核對兩端步號，T041 重算指標 |
| T005 第 2 節，九組 T013 案例 | 九組預期值可由已開始、實際結尾判成功、確認寫入、採用四事件對帳。第 1、2、5 組保留 false 與成敗或中止差異；第 3、4、6 組中止前未判定另記。第 7、8 組保留判成功後的寫入或採用差額；第 9 組判定異常記兩筆未知，J 為 0 | T013 執行九組測例及回讀 |
| T005 第 2 節，跨批次續錄 | 舊索引 0、1 仍指原嘗試。新 `run_id` 的輪次從 0 起，新批計 2／1／1／1，新增索引為 2。新寫入筆數可用確認總數 3 減原有筆數 2 核對 | 正式採用續錄前以實際 Recorder 版本測試 |

## 可重跑的文件檢查

在本 PR 工作樹根目錄以 Python 3 執行；不需要 Isaac Sim 或額外套件。

```bash
python - <<'PY'
from pathlib import Path
import re

paths = [Path('docs/entry-level/attempt-record-contract.md'),
         Path('docs/entry-level/t004-contract-validation.md')]
links = tables = 0
for path in paths:
    text = path.read_text(encoding='utf-8')
    assert len(re.findall(r'(?m)^```', text)) % 2 == 0, path
    for target in re.findall(r'\]\(([^)]+)\)', text):
        if '://' not in target:
            assert (path.parent / target.split('#')[0]).exists(), target
            links += 1
    for table in re.findall(r'(?m)^\|.*(?:\n\|.*)+', text):
        assert len({len(line.split('|')) for line in table.splitlines()}) == 1, path
        tables += 1
text = paths[0].read_text(encoding='utf-8')
fields = ['experiment_name', 'run_id', 'round_id', 'env_id', 'case_id',
          'repeat_id', 'manifest_ref', 'scene_ref', 'attempt_status', 'end_reason',
          'sm_result', 'public_geometry',
          'write_status', 'saved_episode_index', 'included',
          'object_results_ref', 'in_box_at_end', 'last_observed_stage',
          'start_step', 'first_success_step', 'end_step', 'trace_ref',
          'video_refs', 'abnormal_start_step', 'observed_problem',
          'expected_behavior', 'cause_hypothesis', 'cause_status',
          'review_status', 'missing_reasons']
assert all(field in text for field in fields)
assert '非實測試填例' in text and '待查' in text
print(f'PASS: {links} local links, {tables} tables, {len(fields)} required fields')
PY
git diff --check origin/main
git diff --stat origin/main
```

**驗證限制。** 靜態檢查只確認欄位出現在文件及 Markdown 結構可讀；失敗現象與原因假設的區分由人工核對。這不證明 Recorder 已產生紀錄、影片可對時或軌跡足以重播。工程驗收仍依 T005、T013、T025 與 T041 執行，本次未啟動模擬、錄製、訓練或雲端。
