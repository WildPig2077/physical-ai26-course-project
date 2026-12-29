"""Archived paired counts should be reproducible without loading a simulator."""
import csv

import pytest

from scripts.analysis import house_side_families as family


def test_four_batches_and_both_end_faces():
    rows = family.collect()
    assert len({r["family_seed"] for r in rows}) == len(rows) == 48
    assert family.count(rows, "placed", "both") == dict(before=31, after=41, gained=10, lost=0, n=48)
    assert family.count(rows, "stacked", "both") == dict(before=27, after=38, gained=12, lost=1, n=48)
    for outcome, a, b in (("placed", 79, 89), ("stacked", 75, 85)):
        counts = [family.count(rows, outcome, d) for d in family.DIRECTIONS]
        assert sum(c["before"] for c in counts) == a
        assert sum(c["after"] for c in counts) == b


def test_signed_counts_match_the_published_rows():
    rows = family.collect()
    expected = [{key: str(value) for key, value in row.items()} for row in rows]
    with (family.EVIDENCE / "side-families.csv").open(encoding="utf-8", newline="") as f:
        assert list(csv.DictReader(f)) == expected
    for suffix, a, b in [("minus90", 38, 43), ("plus90", 41, 46)]:
        counts = family.count(rows, "placed", suffix)
        assert (counts["before"], counts["after"]) == (a, b)


def batch():
    with (family.EVIDENCE / "recovery-9321.csv").open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


@pytest.mark.parametrize("bad", ["index", "family_seed", "pilot_seed", "after_placed", "before_stacked"])
def test_reject_missing_key_or_outcome(bad):
    rows = batch()
    rows[0][bad] = ""
    with pytest.raises(ValueError):
        list(family.pair_rows(9321, rows))


def test_reject_duplicate_or_selected_cases():
    rows = batch()
    for sequence in (rows[:8], rows+rows, [rows[1]]+rows[1:], rows[::-1]):
        with pytest.raises(ValueError):
            list(family.pair_rows(9321, sequence))


@pytest.mark.parametrize("key", ["geometry_30", "arm_clear_30", "supported_30", "speed_only"])
def test_reject_contradictory_placement(key):
    rows = batch()
    row = next(r for r in rows if r["after_placed"] == "1" and r["after_speed_only"] == "1")
    row["after_"+key] = "0"
    with pytest.raises(ValueError):
        list(family.pair_rows(9321, rows))
