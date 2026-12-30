"""CPU-only tests of the cloud comparison. No private archives required."""
import csv
import json

import numpy as np
import pytest

from scripts.diagnostics.house_righting import compare_55 as c


def batch(arm="A", seed=9321, demos=55):
    specs = c.audit.case_specs(c.IDS, pilot_seed=seed)
    return [dict(arm=arm, case=f"{seed}-{i}", family_seed=specs[i][0]["family_seed"],
                 trial_sha256="1"*64, trace_sha256="2"*64, model_sha256=c.MODEL[demos],
                 build_sha256=c.BUILDS[demos][arm], **{k:"0"*64 for k in c.MATCH},
                 steps=1178, termination="sustained_stack", stacked=1, placed=1,
                 speed_only=0, red_over_ticks=0, green_over_ticks=0,
                 righted_at_440=1, executed=1, verified_images=20,
                 pre236="3"*64, front236="4"*64, pad_slide=0,
                 table_contact=0, table_ticks=0, table_peak_N=0., zero_force_table_ticks=3)
            for i in c.IDS]


def test_closed_denominators_and_pair_changes_retain_prefix_differences():
    rows = [r for seed in c.SEEDS for arm in c.ARMS for r in batch(arm,seed)]
    rows[0].update(steps=1200, verified_images=22, stacked=0, termination="stack_timeout", speed_only=1, red_over_ticks=1)
    rows[24].update(start="5"*64, prefix_state="5"*64, table_contact=1, table_ticks=1, table_peak_N=1.56)
    rows[25].update(steps=440, verified_images=16, stacked=0, placed=0, executed=0, termination="no_visual_handoff")
    d = c.summarize(rows)
    assert d["complete"] and d["n"] == 96 and d["missing_seeds"] == []
    assert d["arms"]["A"]["speed_only_cases"] == ["9318-56"]
    assert d["arms"]["B"]["table_cases"] == ["9318-56"]
    ab = d["pairs"]["A-B"]
    assert ab["stacked"] == dict(control=95,candidate=95,gained=["9318-56"],lost=["9318-57"])
    assert ab["placed"]["lost"] == ["9318-57"] and not ab["placed"]["gained"]
    assert ab["same_start"] == ab["same_prefix_state"] == 95
    assert ab["both_stacked"] == 94 and ab["median_paired_delta_s"] == 0
    assert ab["matching_prefix"]["n"] == 95
    assert ab["matching_prefix"]["stacked"]["gained"] == []


def test_partial_launch_sets_count_each_arm_and_intersection_separately():
    rows = [r for s in c.SEEDS for arm in ("A","B") for r in batch(arm,s)] + batch("G2")
    d = c.summarize(rows)
    assert not d["complete"] and d["n"] == 24
    assert d["arms"]["A"]["complete"] and d["pairs"]["A-B"]["n"] == 96
    assert d["common_arms"]["A"]["n"] == d["common_arms"]["G2"]["n"] == 24
    assert not d["all_arms"]["arms"]["A"]["n"]
    assert d["arms"]["G2"]["missing_seeds"] == [9318,9322,9323]
    assert d["pairs"]["B-G2"]["n"] == 24 and d["pairs"]["B-G2"]["same_front440"] == 24
    assert d["by_seed"]["9318"]["arms"]["G2"]["median_success_s"] is None


def test_last_terminal_support_does_not_relabel_timeout_or_failed_placement():
    a = batch()
    for r in a:
        r.update(steps=1200, verified_images=22, stacked=0, placed=0, termination="stack_timeout",
                 last_terminal_support_steps=150, verified_physical_end=True)
    a[1].update(placed=1,speed_only=1,green_over_ticks=2)
    result = c.summarize(a)["arms"]["A"]
    assert result["stacked"] == 0 and result["placed"] == result["speed_only"] == 1
    assert result["median_success_s"] is None and result["table_contact"] == 0


@pytest.mark.parametrize("name,trial,summary", [
    ("vb21",9322,9322), ("vb21",9321,9322), ("vb21",9322,9321), ("vbcorrect21",9321,9321),
])
def test_directory_trial_and_batch_seed_must_agree(tmp_path,name,trial,summary):
    root = tmp_path/name
    root.mkdir()
    for key,s in (("trial",trial),("summary",summary)):
        (root/(key+".json")).write_text(json.dumps(dict(seed=s)), encoding="utf-8")
    with pytest.raises(ValueError,match="seed mismatch"):
        c.launch(root,"B",9321,"0"*64)


@pytest.mark.parametrize("change", [
    lambda b:b[0].update(trial_sha256="3"*64),
    lambda b:b[0].update(family_seed=4),
    lambda b:b[0].update(verified_images=0),
    lambda b:b[0].update(build_sha256=c.BUILDS[55]["G2"]),
    lambda b:b[0].update(model_sha256="9"*64),
    lambda b:b[0].update(stacked=0, placed=1, speed_only=1, termination="stack_timeout", steps=1200, verified_images=22),
    lambda b:b[0].update(table_peak_N=2.),
    lambda b:b[0].update(termination="stack_timeout"),
    lambda b:b[0].update(steps=1201),
    lambda b:b[0].update(case=b[1]["case"]),
    lambda b:b.reverse(), lambda b:b.pop(),
])
def test_reject_incomplete_mixed_or_inconsistent_batches(change):
    b = batch("B")
    change(b)
    with pytest.raises(ValueError):
        c.summarize(batch()+b)


def test_matching_but_wrong_family_in_both_runs_is_still_rejected():
    a, b = batch(), batch("B")
    a[0]["family_seed"] = b[0]["family_seed"] = a[2]["family_seed"]
    with pytest.raises(ValueError, match="family mismatch"):
        c.summarize(a+b)


def test_csv_roundtrip_uses_original_success_common_duration(tmp_path):
    a,b = batch(),batch("B")
    for r in b:
        r["steps"] = 1190
    path = tmp_path/"evidence.csv"
    with path.open("w",encoding="utf-8",newline="") as f:
        out=csv.DictWriter(f,fieldnames=list(a[0]))
        out.writeheader()
        out.writerows(a+b)
    report = c.summarize(list(c.read_cases(path)))
    assert report == c.summarize(a+b)
    assert report["arms"]["A"]["median_success_s"] == 1178/60
    assert report["pairs"]["A-B"]["median_paired_delta_s"] == 12/60


def test_pair_csv_must_match_reconstructed_prefix_and_arm_hashes():
    a, b = batch(), batch("B")
    b[0].update(prefix_command="4"*64, front440="f"*64)
    rows = []
    for x,y in zip(a,b):
        r = dict(case=x["case"],family_seed=str(x["family_seed"]))
        r.update({"same_"+k:str(int(x[k] == y[k])) for k in c.MATCH})
        for tag,z in (("control_",x),("candidate_",y)):
            r[tag+"complete_launch"] = "1"
            r.update({tag+k:str(v) for k,v in z.items()})
        rows.append(r)
    report = dict(model_sha256=c.MODEL[55], seeds=[9321], indices=c.IDS, n=24,
                  stacked=c.transitions(a,b,"stacked"), placed=c.transitions(a,b,"placed"),
                  prefix_mismatches={"same_"+k:[r["case"] for r in rows if r["same_"+k] == "0"]
                                     for k in c.MATCH})
    c.verify_pair(rows,report,a,b,9321)
    for k,v in (("candidate_complete_launch","0"),("candidate_trace_sha256","3"*64),
                ("control_stacked","0"),("same_prefix_command","1"),("same_front440","1"),
                ("family_seed","1"),("case","9322-56")):
        with pytest.raises(ValueError):
            c.verify_pair([dict(rows[0],**{k:v}),*rows[1:]],report,a,b,9321)
    with pytest.raises(ValueError):
        c.verify_pair(rows,dict(report,seeds=[9322]),a,b,9321)


def test_vg_g1_and_partial_g2_cannot_replace_the_complete_cloud_run(tmp_path):
    root = tmp_path/"vh22"
    root.mkdir()
    trial = root/"trial.json"
    trial.write_text(json.dumps(dict(seed=9322, source_sha256={"model.npz": c.MODEL[55]})),encoding="utf-8")
    with pytest.raises(FileNotFoundError):
        c.launch(root,"G2",9322,c.DIGEST(trial))
    (root/"summary.json").write_text(json.dumps(dict(seed=9322,protocol_sha256=c.DIGEST(trial))),encoding="utf-8")
    with pytest.raises(ValueError,match="cloud build"):
        c.launch(root,"G2",9322,c.DIGEST(trial))


def test_two_checkpoints_cannot_mix_even_for_the_same_protocol_and_seed():
    a, b = batch("A", demos=7), batch("B", demos=7)
    report = c.summarize(a+b, demos=7)
    assert report["demos"] == 7 and report["model_sha256"].startswith("8437a65b151e")
    assert report["arms"]["A"]["n"] == report["arms"]["B"]["n"] == 24
    assert c.directory("G2",9318,7) == "wh18" and c.directory("G2",9318,55) == "vh18"
    for rows, demos in ((a+b,55), (batch()+b,7), (a+batch("B"),55)):
        with pytest.raises(ValueError, match="model"):
            c.summarize(rows,demos)


def test_7_demo_extraction_uses_team82_not_local_windows_targeted_runs(tmp_path,monkeypatch):
    (tmp_path/"integrated7-h-9321-summary.json").write_text(json.dumps(dict(
        trial_sha256=[dict(seed=9321,control="1"*64,candidate="1"*64)])),encoding="utf-8")
    (tmp_path/"integrated7-h-9321.csv").touch()
    roots = []

    def record(root, arm, seed, pin, demos):
        roots.append(root)
        return batch(arm,seed,demos)

    for d in ("wa21","wh21"):
        root = tmp_path/"team82"/d
        root.mkdir(parents=True)
        (root/"trial.json").write_text('{"source_sha256":{}}',encoding="utf-8")
    monkeypatch.setattr(c,"verify_protocol",lambda *args:None)
    monkeypatch.setattr(c,"launch",record)
    monkeypatch.setattr(c,"verify_pair",lambda *args:None)
    assert len(list(c.extract(tmp_path,tmp_path,7))) == 48
    assert roots == [tmp_path/"team82"/"wa21",tmp_path/"team82"/"wh21"]
    assert not list(c.extract(tmp_path,tmp_path,55))


def test_g4_has_its_own_denominator_and_only_counts_actual_slides():
    rows = [r for s in c.SEEDS for arm in ("A","B","G2") for r in batch(arm,s)]
    trial = batch("G4")
    trial[1].update(pad_slide=1,front236="7"*64,prefix_command="8"*64)
    trial[2].update(pre236="6"*64,prefix_state="8"*64)
    report = c.summarize(rows+trial)
    assert report["complete"] and report["n"] == 96
    assert not report["all_arms"]["complete"] and report["all_arms"]["n"] == 24
    assert report["all_arms"]["arms"]["G4"]["n"] == report["all_arms"]["arms"]["A"]["n"] == 24
    assert report["arms"]["G4"]["pad_slide_cases"] == ["9321-57"]
    pair = report["pairs"]["G2-G4"]
    assert pair["n"] == 24 and pair["matching_prefix"]["n"] == 22
    assert pair["matching_236"] == dict(n=23,same_front236=22,slide_cases=["9321-57"])
    trial[0]["build_sha256"] = c.BUILDS[55]["G2"]
    with pytest.raises(ValueError,match="build"):
        c.summarize(rows+trial)


def test_integrated_source_map_must_include_exact_tracker_hash():
    code = {key:"1"*64 for key in (*c.CHANGED,*c.TRACK_SOURCES,"side_reposition.py")}
    report = dict(candidate_code=code,candidate_retry_ridge=True,candidate_pixel_margin=True,
                  candidate_requested_extra_drop_mm=0.,candidate_push_flags=list(c.TRACK_FLAGS))
    c.verify_protocol(report,"G4","candidate",code)
    with pytest.raises(ValueError,match="reported sources"):
        c.verify_protocol(report,"G4","candidate",{**code,"ridge_track.py":"9"*64})


def test_command_change_reports_first_issued_step_and_common_interval_only():
    a = np.zeros((440, 8), np.float32)
    b = np.zeros((1178, 8), np.float32)
    assert c.command_delta(a, a)["same_full_action"] == 1
    assert c.command_delta(a, b) == dict(common_steps=440, first_command_delta=None,
                                        first_arm_delta_rad=None, first_grip_changed=None,
                                        same_full_action=0)
    b[236, :2] = [.25, -.5]
    b[237, 1] = 1.
    assert c.command_delta(a, b) == dict(common_steps=440, first_command_delta=237,
                                        first_arm_delta_rad=.5, first_grip_changed=0,
                                        same_full_action=0)
    b[0, 7] = -1
    assert c.command_delta(a, b)["first_command_delta"] == 1
    assert c.command_delta(a, b)["first_grip_changed"] == 1
    assert c.command_delta(a, b)["first_arm_delta_rad"] == 0


def test_compare_236_does_not_confuse_matching_estimates_and_matching_images(monkeypatch):
    rows = batch()+batch("G2")+batch("G4")
    rows[48].update(front236="a"*64, pad_slide=1)

    def command(raw, row, demos):
        event = {"reason":"normal"}
        if row["case"].endswith("-56"):
            event.update(observation={"turn_deg":9})
            if row["arm"] == "G4":
                event.update(reason="pad_slide",pad_shift_mm=6.4)
        return dict(action=np.zeros((1178,8),np.float32), tilt=45., event=event, front0="rgb", pose=[])

    monkeypatch.setattr(c, "read_command", command)
    result = list(c.command_rows(None, rows, 55))
    assert len(result) == 24 and result[0]["case"] == "9321-56"
    assert result[0]["same_front236"] == 0 and result[0]["same_observation236"] == 1
    assert result[0]["G4_pad_slide"] == 1 and result[0]["G4_pad_shift_mm"] == 6.4
    assert result[1]["same_observation236"] is None
