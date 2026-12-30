"""Rebuild the side-start charts and cross-check transfer diagnostics from the repository."""
from collections import Counter
import csv
import hashlib
import json
from xml.etree import ElementTree

from scripts.analysis.plot_house_outcomes import EVIDENCE, outcomes, read_table, render


def check_chart(demos):
    groups = outcomes(EVIDENCE, demos)
    svg = render(groups, demos)
    ElementTree.fromstring(svg)
    assert svg == (EVIDENCE / f"side-results-{demos}.svg").read_text(encoding="utf-8")
    return groups


def test_published_55_demo_chart_and_new_scene_results():
    groups = check_chart(55)
    paired = read_table(EVIDENCE / "transfer55-a-g4-9324-9325.csv")
    assert len(paired) == 48
    assert sum(int(row["same_full_action"]) for row in paired) == 43
    families = Counter()
    failures = set()
    for seed in (9324, 9325):
        a, g4 = groups[seed, "A"], groups[seed, "G4"]
        assert a == g4
        for i, (strict, placed, table, family) in a.items():
            assert strict == placed and not table
            families[family] += strict
            if not strict:
                failures.add(f"{seed}-{i}")
    assert Counter(families.values()) == {0: 1, 1: 6, 2: 17}
    assert len(failures) == 8
    diagnostics = read_table(EVIDENCE / "transfer55-diagnostics.csv")
    pairs = {r["case"]: r for r in paired}
    for arm, prefix in [("A", "control_"), ("G4", "candidate_")]:
        subset = [r for r in diagnostics if r["arm"] == arm]
        assert {r["case"] for r in subset if r["stacked"] == "0"} == failures
        assert {r["case"] for r in subset if r["stacked"] == "1"} == {"9324-65", "9325-68"}
        for r in subset:
            assert r["trace_sha256"] == pairs[r["case"]][prefix+"trace_sha256"]
            assert r["termination"] == pairs[r["case"]][prefix+"termination"]
            assert r["stacked"] == pairs[r["case"]][prefix+"stacked"]


def test_a_repeated_or_incomplete_transfer_table_is_rejected(tmp_path):
    (tmp_path / "advanced55-cases.csv").write_bytes((EVIDENCE / "advanced55-cases.csv").read_bytes())
    file = tmp_path / "transfer55-a-g4-9324-9325.csv"
    rows = read_table(EVIDENCE / file.name)
    for batch in (rows[:-1], rows[:-1] + [rows[1]]):
        with file.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(batch)
        try:
            outcomes(tmp_path, 55)
        except ValueError as exc:
            assert "cases" in str(exc) or "duplicate" in str(exc)
        else:
            raise AssertionError("A changed list of cases was accepted")


def test_published_7_demo_chart():
    assert len(check_chart(7)) == 16


def test_seven_demo_retry_audit_matches_its_evidence():
    audit = json.loads((EVIDENCE / "seven-case70-audit.json").read_text(encoding="utf-8"))
    cases = EVIDENCE / "advanced7-cases.csv"
    assert audit["cases_file"] == cases.name
    assert audit["cases_sha256"] == hashlib.sha256(cases.read_bytes()).hexdigest()
    data = read_table(cases)
    b = [r for r in data if r["arm"] == "B"]
    assert len(b) == audit["B"]["requested_episodes"] == 96
    assert sum(int(r["executed"]) for r in b) == audit["B"]["executed_followups"]
    assert not audit["B"]["extra_drop_applied_cases"]
    matched = {r["arm"]: r for r in data if r["case"] == audit["case"]}
    assert matched.keys() == audit["arms"].keys() == {"A", "B", "G2", "G4"}
    for arm, item in audit["arms"].items():
        row = matched[arm]
        assert audit["model_sha256"] == row["model_sha256"]
        assert item["trace_sha256"] == row["trace_sha256"]
        assert item["termination"] == row["termination"]
        assert item["steps"] == int(row["steps"])
        assert item["stacked"] == bool(int(row["stacked"]))
