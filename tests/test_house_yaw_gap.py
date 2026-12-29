"""Geometry-only selection tests. No checkpoints, images, simulator or run outputs."""
import csv
import hashlib
import io

import pytest

from scripts.diagnostics import house_yaw_gap_rollout as launch
from scripts.diagnostics import house_yaw_gap_select as choose


class Geometry:
    def __init__(self, rows):
        self.content = choose.encode(rows).decode("utf8")

    def open(self, **_):
        return io.StringIO(self.content)


def original_cells():
    keys = ("source", "seed", "index", "rel_xy", "turn_bin", *choose.cov.POSE)
    with choose.DEFAULT.open(encoding="utf-8-sig", newline="") as f:
        return [{k: row[k] for k in keys} for row in csv.DictReader(f) if row["source"] == "D_rgb"]


def test_geometry_only_first_occurrence_and_pinned_order():
    # No training rows, images, planning fields or outcomes are needed for the same list.
    source = Geometry(original_cells())
    chosen = choose.select(source)
    assert len(chosen) == len({r["family_seed"] for r in chosen}) == 21
    assert {(r["rel_xy"], r["turn_bin"]) for r in chosen} == choose.missing(source)
    assert hashlib.sha256(choose.encode(chosen)).hexdigest() == launch.PIN
    used = {f["family_seed"] for s in range(9317, 9321) for f, v, *_ in choose.reset.cases(s) if v == "D"}
    remaining = choose.missing(source)
    picked = []
    for seed in range(9401, 9412):
        for index, (family, variant, a, b, _) in enumerate(choose.reset.cases(seed)):
            if variant != "D":
                continue
            x = choose.cov.features(*family["red_center_xy_m"], *family["green_center_xy_m"], a, b)
            cell = x["rel_xy"], x["turn_bin"]
            key = family["family_seed"]
            if key not in used and cell in remaining:
                picked.append((seed, index, key))
                used.add(key)
                remaining.remove(cell)
    assert not remaining and picked == [(r["seed"], r["index"], r["family_seed"]) for r in chosen]


@pytest.mark.parametrize("change", ("missing", "duplicate", "moved"))
def test_bad_coverage_fails_closed(change):
    rows = original_cells()
    if change == "missing":
        rows.pop()
    elif change == "duplicate":
        rows.append(rows[0])
    else:
        rows[0]["rel_xy"] = "-1"
    with pytest.raises(ValueError):
        choose.select(Geometry(rows))


def test_rollout_accepts_only_frozen_sequence():
    class File:
        def read_bytes(self):
            return choose.encode(rows)

    rows = choose.select()
    groups = launch.designs(File())
    assert [(s, i) for s, indices in groups for i in indices] == [(r["seed"], r["index"]) for r in rows]
    rows.reverse()
    with pytest.raises(ValueError, match="selection"):
        launch.designs(File())


def test_measurement_uses_post_warmup_state():
    from scripts.diagnostics.house_yaw_gap_audit import measured

    geometry = {k: ((0., 0., 0.), (1., 0., 0.)) for k in launch.run.replay.BLOCKS}
    state = dict(object_position={"red_block": [3.45, .80, .4], "green_block": [3.25, .90, .4]},
                 object_quat_wxyz={"red_block": [1., 0., 0., 0.], "green_block": [1., 0., 0., 0.]},
                 reset={"object_position": {}}, cameras={})
    x = choose.cov.features(*measured(state, geometry))
    assert (x["rel_xy"], x["turn_bin"]) == (3, 3)
