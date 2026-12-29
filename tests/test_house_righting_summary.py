from pathlib import Path

import pytest

from scripts.diagnostics.house_righting import summary


@pytest.mark.parametrize("issue", ["missing", "repeated", "reordered", "partial", "seed", "height", "kind", None])
def test_complete_side_start_arm(monkeypatch, issue):
    calls = []

    def batch(path, kind, model, *, legacy, raise_mm, pilot_seed):
        assert legacy and kind == "vision" and raise_mm == 3 and pilot_seed == 9318
        calls.append(path.name)
        start = 56 if path.name == "bnew31" else 68
        rows = [dict(dict.fromkeys(summary.COLS), index=i, complete_launch=True, kind=kind,
                     assigned_raise_mm=raise_mm, pilot_seed=pilot_seed) for i in range(start, start+12)]
        if issue == "missing":
            rows.pop()
        if issue == "repeated":
            rows[-1] = rows[0]
        if issue == "reordered":
            rows.reverse()
        if issue == "seed":
            rows[0]["pilot_seed"] = 9317
        if issue == "height":
            rows[0]["assigned_raise_mm"] = 2
        if issue == "kind":
            rows[0]["kind"] = "known"
        if issue == "partial":
            rows[0]["complete_launch"] = 0
        return rows

    monkeypatch.setattr(summary.audit, "batch", batch)
    result = summary.trial_rows(Path("trial"), "b-new-3", Path("model.npz"), True)
    if issue:
        with pytest.raises(ValueError):
            list(result)
    else:
        rows = list(result)
        assert calls == ["bnew31", "bnew32"] and len(rows) == 24
        assert len({(r["family_seed"], r["roll_deg"]) for r in rows}) == 24
        assert [r["roll_deg"] for r in rows] == [-90, 90]*12
