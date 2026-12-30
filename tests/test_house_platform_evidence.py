"""Reconcile the published G2 platform comparison without a simulator or raw images."""
import csv
from collections import Counter
import hashlib
import json
from pathlib import Path

from scripts.analysis.compare_g2 import canonical, quat_gap


EVIDENCE = Path(__file__).resolve().parents[1] / "docs" / "advanced-level" / "evidence"


def read_csv(name):
    with (EVIDENCE / name).open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def lf_digest(name):
    return hashlib.sha256((EVIDENCE / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def test_g2_platform_pairs_are_the_same_96_nominal_scenes_and_verdicts():
    report = json.loads((EVIDENCE / "g2-platform-summary.json").read_bytes())
    assert lf_digest("g2-platform-pairs.csv") == report["csv_sha256"]
    rows = read_csv("g2-platform-pairs.csv")
    assert len(rows) == report["pairs"] == 96
    counts = Counter()
    for i, seed in enumerate((9318, 9321, 9322, 9323)):
        diag = "fullwh22" if seed == 9322 else f"win-full{seed % 100}"
        win = json.loads((EVIDENCE / f"diag-{diag}.json").read_bytes())
        linux_file = f"integrated55-h-{seed}.csv"
        links = report["source_fingerprints"][str(seed)]
        assert canonical(win) == links["windows_diag_canonical"]
        assert win["strict_batch_pass"] and win["pilot_seed"] == seed
        assert lf_digest(linux_file) == links["linux_candidate_csv_lf"]
        group = rows[24 * i:24 * (i + 1)]
        for idx, item, w, l in zip(range(56, 80), group, win["rows"], read_csv(linux_file), strict=True):
            assert item["case"] == l["case"] == f"{seed}-{idx}"
            assert item["family_seed"] == l["family_seed"] and item["nominal_pair"] == "1"
            assert w["index"] == idx and w["audit_pass"]
            assert w["trace_sha256"] == item["windows_trace_sha256"]
            assert l["candidate_trace_sha256"] == item["linux_trace_sha256"]
            assert int(item["windows_stacked"]) == w["accepted_success"]
            assert item["linux_stacked"] == l["candidate_stacked"]
            key = (w["accepted_success"], bool(int(l["candidate_stacked"])))
            label = {(True, True): "both", (False, False): "neither",
                     (False, True): "linux_only", (True, False): "windows_only"}[key]
            assert label == item["result"]
            counts[label] += 1
    assert counts == report["pair_counts"]
    assert {k: sum(int(r[k]) for r in rows) for k in report["totals"]} == report["totals"]


def test_quaternion_sign_does_not_change_platform_orientation_gap():
    q = (0.5, -0.5, 0.5, -0.5)
    assert quat_gap(q, [-v for v in q]) == 0
    assert abs(quat_gap((1, 0, 0, 0), (0, 1, 0, 0)) - 180) < 1e-10
