"""Paired grasp evidence. No Isaac Sim, checkpoints or private archives needed."""
import io
import json
import sys

import numpy as np
import pytest

from scripts.analysis import house_grasp_pairs as pairs
from scripts.diagnostics.house_righting import audit, grasp_dwell, rollout, verify_saved


def run(seed, *, candidate=False, ids=(60, 61)):
    records = []
    for i in ids:
        win = int((i == 60) == candidate)
        record = dict(index=i, pilot_seed=seed, family_seed=seed*100+i//2, complete_launch=1,
                      start="a", prefix_command="b", prefix_state="c", front440="d",
                      stacked=win, placed=win, speed_only=0, gap_rejected=1-win,
                      gap_retry_executed=0, extra_drop_applied_mm=0.,
                      **{k:0 if win else None for k in pairs.CONTACTS})
        records.append(record)
    return dict(common={"model.npz":"same", "success.py":"same"}, code={"grasp_dwell.py":str(candidate)},
                trial_sha256="t", indices=list(ids), rows=records)


def test_keep_mismatch_and_distinct_scores_and_missing_contact_windows():
    a, b = run(9323), run(9323, candidate=True)
    b["rows"][0].update(prefix_state="different", front440="other", stacked=0, speed_only=1,
                        preclose_roof_ticks=3, gap_retry_executed=1)
    rows, report = pairs.compare([a], [b], [9323], [60, 61])
    assert report["n"] == len(rows) == 2
    assert report["placed"] == dict(control=1, candidate=1, gained=["9323-60"], lost=["9323-61"])
    assert report["stacked"] == dict(control=1, candidate=0, gained=[], lost=["9323-61"])
    assert report["candidate"]["preclose_roof_ticks"] == dict(observed=1, cases=["9323-60"])
    assert report["candidate"]["gap_retry_executed"]["cases"] == ["9323-60"]
    assert report["prefix_mismatches"]["same_prefix_state"] == ["9323-60"]
    assert rows[0]["same_prefix_command"] == 1 and rows[0]["same_front440"] == 0
    assert rows[0]["control_preclose_roof_ticks"] is None


def test_four_whole_launches_keep_repeated_indices_distinct():
    a = [run(seed, ids=pairs.IDS) for seed in pairs.SEEDS]
    b = [run(seed, ids=pairs.IDS, candidate=True) for seed in pairs.SEEDS]
    rows, report = pairs.compare(a, b, pairs.SEEDS, pairs.IDS)
    assert len({r["case"] for r in rows}) == report["n"] == 96
    assert report["placed"]["gained"] == ["9318-60", "9321-60", "9322-60", "9323-60"]
    b[-1]["code"]["grasp_dwell.py"] = "another build"
    with pytest.raises(ValueError, match="mixed builds"):
        pairs.compare(a, b, pairs.SEEDS, pairs.IDS)


@pytest.mark.parametrize("change", [
    lambda b: b["rows"][0].update(complete_launch=0),
    lambda b: b["rows"][0].update(family_seed=4),
    lambda b: b["rows"][1].update(pilot_seed=9322),
    lambda b: b["rows"].reverse(),
    lambda b: b["indices"].reverse(),
    lambda b: b["rows"].pop(),
    lambda b: b["rows"][0].update(index=61),
    lambda b: b["common"].update({"model.npz":"other"}),
    lambda b: b["common"].update({"success.py":"other"}),
])
def test_incomplete_mispaired_or_uncontrolled_launch_rejected(change):
    a, b = run(9323), run(9323, candidate=True)
    change(b)
    with pytest.raises(ValueError):
        pairs.compare([a], [b], [9323], [60, 61])


def test_no_implicit_subsets_or_double_counting():
    a = run(9323)
    with pytest.raises(ValueError, match="seeds"):
        pairs.compare([a, a], [a, a], [9323, 9323], [60, 61])
    with pytest.raises(ValueError, match="cases"):
        pairs.compare([a], [a], [9323], pairs.IDS)
    with pytest.raises(ValueError, match="indices"):
        pairs.compare([a], [a], [9323], [60, 60])
    with pytest.raises(ValueError, match="launch"):
        pairs.compare([], [a], [9323], [60, 61])


def test_count_bilateral_while_closed_and_mutual_finger_contacts_once_per_tick():
    trace = dict(action=np.ones((448, 8)), pair_N=np.zeros((449, 11, 17, 3)),
                 contacts=np.zeros((449, 7)), red_center_m=np.zeros((449, 3)))
    trace["action"][441:446, 7] = -1  # closed steps 442 through 446 inclusive
    trace["contacts"][441:448, 3:5] = 1.
    trace["contacts"][443:445, 4] = 0.
    trace["red_center_m"][446, 2] = .175
    trace["red_center_m"][447, 2] = .2
    trace["pair_N"][440:442, 9, 16, 2] = 1.
    trace["pair_N"][441, 10, 15, 2] = -1.
    assert pairs.grip(trace, 442) == dict(closed_ticks=5, bilateral_ticks=3, finger_self_ticks=1, lift_mm=175.)
    assert all(v is None for v in pairs.grip({}, None).values())


def test_requested_extra_height_is_not_an_applied_intervention(tmp_path, monkeypatch):
    row = dict(executed_followup=True, input=dict(red_yaw_deg=0),
               new_cameras={"front":{"rgb_sha256":"f"}},
               grasp_guard=dict(ridge_shift_mm=-18., nominal_gap_mm=5.8))
    monkeypatch.setattr(verify_saved, "_rgb", lambda *args: None)
    monkeypatch.setattr(grasp_dwell, "_original",
                        lambda *args: (None, None, {"violations":["approach_bridge_gap"]}, {}))
    trace = {"joint_pos":np.zeros((441, 9))}
    result = pairs.intervention(row, trace, tmp_path, None, 4.)
    assert result["gap_retry_executed"] and result["extra_drop_applied_mm"] == 0.
    row["grasp_guard"].update(ridge_shift_mm=-19.5, ridge_drop_mm=5.5, begin=211,
                              preclose_ticks=4, extra_drop_mm=4.)
    assert pairs.intervention(row, trace, tmp_path, None, 4.)["extra_drop_applied_mm"] == 4.
    with pytest.raises(ValueError, match="lowered grasp"):
        pairs.intervention(row, trace, tmp_path, None, 2.)


def test_audit_receives_full_launch_without_index_filter_and_explicit_pin(tmp_path, monkeypatch):
    weight = tmp_path/"model.npz"
    pin = "f"*64
    source = dict.fromkeys(pairs.CHANGED, "c"*64)
    source["model.npz"] = pin
    trial = dict(indices=[62], ridge_extra_drop_mm=4., source_sha256=source)
    (tmp_path/"trial.json").write_text(json.dumps(trial))
    expected = dict(raise_mm=3, pilot_seed=9323, gate_trim=True, recovery=True,
                    refined_handoff=True, ridge_extra_drop_mm=4., model_sha256=pin)

    def batch(root, kind, path, **options):
        assert (root, kind, path) == (tmp_path, "vision", weight)
        assert options == expected
        return [dict(index=62)]

    monkeypatch.setattr(audit, "batch", batch)
    monkeypatch.setattr(rollout, "source_files", lambda *a, **k: [weight])
    monkeypatch.setattr(audit.yaw.student, "VisualIL", lambda *a, **k: type("Student", (), {"model":{}}))
    monkeypatch.setattr(pairs, "episode", lambda root, r, m, d: r)
    assert pairs.audit_launch(tmp_path, 9323, weight, pin, 4.)["rows"] == [dict(index=62)]


def test_worker_preserves_numpy_scalar_measurements(monkeypatch, capsys):
    args = dict(roots=["input"], seeds=[9323], weight="model.npz", pin=None, drop=0., retry=False)
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(args)))
    monkeypatch.setattr(pairs, "audit_launch", lambda *a: {"peak":np.float32(14.25)})
    pairs.worker()
    assert json.loads(capsys.readouterr().out) == [{"peak":14.25}]


def test_only_explicit_margin_comparison_can_change_reposition_source(tmp_path, monkeypatch):
    out = tmp_path/"pairs.csv"
    argv = ["pairs", "--control-code", "a", "--candidate-code", "b", "--control", "a", "--candidate", "b",
            "--model-dir", "v4", "--out", str(out), "--pilot-seed", "9323", "--indices", "60", "61",
            "--control-retry-ridge", "--retry-ridge"]
    seen = []

    def audited(code, roots, seeds, weight, pin, drop, retry, pixel_margin=False, tracked=False):
        assert not tracked
        seen.append((retry, pixel_margin))
        arm = run(9323, candidate=pixel_margin)
        arm["common"]["side_reposition.py"] = str(code)
        if pixel_margin:
            for row in arm["rows"]:
                row["pixel_margin_selected"] = int(row["index"] == 61)
        return [arm]

    monkeypatch.setattr(pairs, "audited", audited)
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(ValueError, match="shared sources"):
        pairs.main()
    monkeypatch.setattr(sys, "argv", argv+["--pixel-margin"])
    pairs.main()
    summary = json.loads((tmp_path/"pairs-summary.json").read_text())
    assert seen[-2:] == [(True, False), (True, True)]
    assert summary["control_retry_ridge"] and summary["candidate_retry_ridge"] and summary["candidate_pixel_margin"]
    assert summary["candidate"]["pixel_margin_selected"] == ["9323-61"]
    assert summary["control_code"]["side_reposition.py"] == "a"
    assert summary["candidate_code"]["side_reposition.py"] == "b"


@pytest.mark.parametrize("error", ["", "missing", "shared"])
def test_explicit_tracked_push_keeps_module_pins_and_shared_checks(tmp_path, monkeypatch, error):
    out = tmp_path/"tracked.csv"
    monkeypatch.setattr(sys, "argv", ["pairs", "--control-code", "a", "--candidate-code", "b",
                        "--control", "old", "--candidate", "new", "--model-dir", "v4",
                        "--out", str(out), "--pilot-seed", "9323", "--indices", "60", "61", "--tracked-push"])

    def audited(code, *args, tracked=False):
        assert tracked == (str(code) == "b")
        arm = run(9323, candidate=tracked)
        if tracked:
            arm["common"].update(dict.fromkeys(pairs.TRACK_SOURCES, "digest"))
            if error == "missing":
                del arm["common"]["ridge_track.py"]
            if error == "shared":
                arm["common"]["success.py"] = "different"
            for row in arm["rows"]:
                row.update(dict.fromkeys(pairs.TRACK_ACTIONS, int(row["index"] == 61)))
        return [arm]

    monkeypatch.setattr(pairs, "audited", audited)
    if error:
        with pytest.raises(ValueError, match="missing push source|different scene"):
            pairs.main()
        assert not out.exists()
        return
    pairs.main()
    report = json.loads((tmp_path/"tracked-summary.json").read_text())
    for key in pairs.TRACK_SOURCES:
        assert report["candidate_code"][key] == "digest"
    for key in pairs.TRACK_ACTIONS:
        assert report["candidate"][key] == ["9323-61"]


def test_cli_writes_no_input_paths_and_refuses_overwrite(tmp_path, monkeypatch):
    out = tmp_path/"pairs.csv"
    monkeypatch.setattr(sys, "argv", ["pairs", "--control-code", "private-a", "--candidate-code", "private-b",
                        "--control", "private-baseline", "--candidate", "private-trial", "--model-dir", "private-v4",
                        "--out", str(out), "--pilot-seed", "9323", "--indices", "60", "61"])
    runs = iter(([run(9323)], [run(9323, candidate=True)]))
    monkeypatch.setattr(pairs, "audited", lambda *a, **kw: next(runs))
    pairs.main()
    summary = (tmp_path/"pairs-summary.json").read_text()
    assert json.loads(summary)["n"] == 2
    assert "private" not in summary+out.read_text()
    with pytest.raises(ValueError, match="fresh"):
        pairs.main()
    monkeypatch.setattr(sys, "argv", sys.argv+["--model-sha256", ""])
    with pytest.raises(ValueError, match="pin"):
        pairs.main()


def test_transfer_registration_is_two_new_12_family_dual_roll_batches():
    import csv

    assert pairs.SEEDS == (9318, 9321, 9322, 9323)
    assert pairs.TRANSFER_SEEDS == (9324, 9325)
    families = pairs.transfer_inputs()
    old = {case[0]["family_seed"] for seed in range(9317,9324)
           for case in rollout.reset.cases(seed, side_sweep=True)}
    assert len(families) == 48 and len(set(families.values())) == 24
    assert not old.intersection(families.values())
    with pairs.TRANSFER_INPUTS.open(encoding="utf-8") as f:
        records = list(csv.DictReader(f))
    for j, seed in enumerate(pairs.TRANSFER_SEEDS):
        specs = list(rollout.reset.cases(seed, side_sweep=True))
        for offset, i in enumerate(pairs.IDS):
            fm, _, r, g, roll = specs[i]
            assert roll == (-90,90)[offset % 2]
            expected = [seed, i, fm["family_seed"], *fm["red_center_xy_m"], *fm["green_center_xy_m"], r, g, roll]
            np.testing.assert_allclose(list(map(float,records[j*24+offset].values())), expected, atol=1e-9, rtol=0)


@pytest.mark.parametrize("seeds,transfer,ids", [
    ([9324],False,pairs.IDS), ([9325],False,pairs.IDS), ([9318,9324],True,pairs.IDS),
    ([9323],True,pairs.IDS), ([9325,9324],True,pairs.IDS), ([9324,9324],True,pairs.IDS),
    ([9324],True,pairs.IDS[::-1]), ([9325],True,pairs.IDS[:-1]),
])
def test_seed_and_order_rejected_before_loading_transfer_trajectories(seeds,transfer,ids):
    with pytest.raises(ValueError,match="seeds|indices"):
        pairs.compare([],[],seeds,ids,transfer_check=transfer)


def transfer_run(seed, candidate):
    result = run(seed, candidate=candidate, ids=pairs.IDS)
    result["common"].update({"model.npz":pairs.TRANSFER_MODEL, "side_reposition.py":str(candidate)})
    if candidate:
        result["common"].update(dict.fromkeys(pairs.TRACK_SOURCES, "G4"))
    families = pairs.transfer_inputs()
    for row in result["rows"]:
        row["family_seed"] = families[seed,row["index"]]
        row["stacked"] = row["placed"] = int(row["index"] in (58, 60 if candidate else 61))
        row.update(table_ticks=int(candidate and row["index"]==60),
                   steps=1178 if row["stacked"] else 1200,
                   front0="front", front236="second", full_action=str(candidate),
                   saved_rgb={"step0000-front":"rgb"})
        if candidate:
            row.update(dict.fromkeys(pairs.TRACK_ACTIONS,0), pixel_margin_selected=0,
                       early_lift_reason="pad_slide" if row["index"]==60 else "normal")
    return result


def transfer_cli(tmp_path):
    return ["pairs","--control-code","a","--candidate-code","t",
            "--control","xa24","xa25","--candidate","xt24","xt25","--model-dir","model-v4",
            "--out",str(tmp_path/"transfer.csv"),"--pilot-seed","9324","9325",
            "--transfer-check","--retry-ridge","--pixel-margin","--tracked-push"]


@pytest.mark.parametrize("bad", [
    "omit transfer", "omit retry", "omit pixel", "omit tracked", "mix", "partial", "7-demo",
    "extra drop", "control retry", "control drop",
])
def test_transfer_cli_fails_closed_before_audit(tmp_path,monkeypatch,bad):
    argv = transfer_cli(tmp_path)
    if bad.startswith("omit"):
        argv.remove(next(k for k in argv if k.startswith("--"+bad.split()[-1])))
    elif bad == "mix":
        argv[argv.index("9324")] = "9323"
    else:
        argv += {"partial":["--indices","56"], "7-demo":["--model-sha256","f"*64],
                 "extra drop":["--ridge-extra-drop-mm","4"], "control retry":["--control-retry-ridge"],
                 "control drop":["--control-drop-mm","2"]}[bad]
    monkeypatch.setattr(sys,"argv",argv)
    monkeypatch.setattr(pairs,"audited",lambda *a,**kw: pytest.fail("unexpected audit"))
    with pytest.raises(ValueError):
        pairs.main()
    assert not (tmp_path/"transfer.csv").exists()


@pytest.mark.parametrize("bad", ["", "family", "controller", "weight", "registration"])
def test_transfer_pin_identity_and_independent_reporting(tmp_path,monkeypatch,bad):
    def build(candidate):
        return pairs.transfer_build(transfer_run(9324,candidate))
    monkeypatch.setattr(pairs,"TRANSFER_BUILDS",{"A":build(False), "G4":build(True)})

    def replay(code, roots, seeds, model, pin, drop, retry, pixel_margin=False, tracked=False, transfer_check=False):
        assert transfer_check and drop == 0 and pin is None
        assert retry == pixel_margin == tracked == (str(code)=="t")
        runs = [transfer_run(s,tracked) for s in seeds]
        for item in runs:
            if bad=="family":
                item["rows"][0]["family_seed"] += 1
            if bad=="controller" and tracked:
                item["common"]["ridge_track.py"] = "G2"
            if bad=="weight":
                item["common"]["model.npz"] = "different"
        return runs

    if bad=="registration":
        path = tmp_path/"changed.csv"
        path.write_bytes(pairs.TRANSFER_INPUTS.read_bytes()+b"\n")
        monkeypatch.setattr(pairs,"TRANSFER_INPUTS",path)
    monkeypatch.setattr(pairs,"audited",replay)
    monkeypatch.setattr(sys,"argv",transfer_cli(tmp_path))
    if bad:
        with pytest.raises(ValueError,match="transfer"):
            pairs.main()
        return
    pairs.main()
    report = json.loads((tmp_path/"transfer-summary.json").read_text())
    assert report["transfer_check"] is True and "Independent" in report["scope"]
    assert report["n"]==48 and report["seeds"]==[9324,9325]
    assert report["model_sha256"]==pairs.TRANSFER_MODEL
    assert report["input_sha256"]==pairs.TRANSFER_INPUT_SHA
    assert report["candidate_code"]["ridge_track.py"]=="G4"
    assert report["candidate"]["table_cases"] == report["candidate"]["pad_slide_cases"] == ["9324-60","9325-60"]
    assert report["candidate"]["strict_timing"] == dict(n=4,median_steps=1178,median_s=1178/60)
    assert report["control"]["strict_timing"]["n"] == 4
    assert report["stacked"]["both"] == ["9324-58","9325-58"] and len(report["stacked"]["neither"]) == 42
    assert len(report["execution_mismatches"]["same_full_action"]) == 48
