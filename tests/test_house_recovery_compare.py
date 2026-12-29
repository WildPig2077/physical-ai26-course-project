"""No simulator, downloaded weights, or real case IDs in the controller."""
from pathlib import Path

import numpy as np
import pytest

from scripts.diagnostics.house_righting import recovery_compare as rec


@pytest.fixture
def manifests(tmp_path, monkeypatch):
    base = [tmp_path/k for k in ("rollout.py","house_xy_yaw_rollout.py","gate_adjust.py","model.npz")]
    full = [*base, tmp_path/"new_adjustment.py", tmp_path/"grasp_guard.py"]
    for p in full:
        p.write_bytes(p.name.encode()+b"\n")

    def source_files(weight, *, raise_mm, gate_trim, recovery=False):
        assert (weight,raise_mm,gate_trim)==(base[-1],3,True)
        return full if recovery else base

    monkeypatch.setattr(rec.rollout, "source_files", source_files)
    def manifest(files):
        return {p.name:rec.audit.yaw.replay.digest(p) for p in files}
    baseline = manifest(base)
    monkeypatch.setitem(rec.audit.yaw.FROZEN, 4, (baseline["model.npz"],"test"))
    monkeypatch.setattr(rec.audit, "TRIM_POLICY", baseline["gate_adjust.py"])
    return base[-1], baseline, manifest(full)


def test_dynamic_recovery_inventory_checks_digests_and_rejects_extras(manifests):
    weight, base, full = manifests
    common, extras = rec.shared_sources(base, full, weight, 9321)
    assert set(common)==set(base)-{"rollout.py"}
    assert extras==["grasp_guard.py","new_adjustment.py"]
    for a,b in ((base,base),(full,full),(base,dict(full,other="x")),
                (base,{**full,"grasp_guard.py":"changed"}),
                (base,{**full,"gate_adjust.py":"changed"}),
                ({**base,"rollout.py":"unrecognized"},full)):
        with pytest.raises(ValueError):
            rec.shared_sources(a,b,weight,9321)


@pytest.mark.parametrize("seed, prefix, wrong", [(9318,"6ae3954d",9322),(9321,"6ae3954d",9322),
                                                (9322,"7a06c9a0",9318)])
def test_archived_runners_are_bound_to_seed_and_control(manifests,seed,prefix,wrong):
    weight, base, full = manifests
    pin, = [digest for digest in rec.audit.PRE_RECOVERY if digest.startswith(prefix)]
    old = {**base,"rollout.py":pin}
    rec.shared_sources(old,full,weight,seed)
    with pytest.raises(ValueError):
        rec.shared_sources(old,full,weight,wrong)
    with pytest.raises(ValueError):
        rec.shared_sources(base,{**full,"rollout.py":pin},weight,seed)


def test_named_pilot_cannot_change_the_archived_xy_wrapper(manifests):
    weight, base, full = manifests
    old = {**base, "run_gate9321.py":rec.audit.ARCHIVED["run_gate9321.py"][0],
           "house_xy_yaw_rollout.py":rec.audit.BASE_YAW}
    old.pop("rollout.py")
    rec.shared_sources(old,full,weight,9321)
    with pytest.raises(ValueError):
        rec.shared_sources({**old,"house_xy_yaw_rollout.py":"changed"},full,weight,9321)


def test_only_full_audited_pairs_in_launch_order(monkeypatch):
    ids = rec.gate.IDS
    batches = {"a":ids[:12], "b":ids[12:], "incomplete":[56]}
    def batch(root, kind, weight, *, raise_mm, pilot_seed, gate_trim, recovery):
        assert (kind,raise_mm,pilot_seed,gate_trim,recovery) == ("vision",3,9322,True,True)
        return [dict(index=i,pilot_seed=9322,gate_trim=1,complete_launch=root.name!="incomplete")
                for i in batches[root.name]]
    monkeypatch.setattr(rec.audit,"batch",batch)
    monkeypatch.setattr(rec.audit,"load",lambda p:dict(source_sha256={},recovery=True))
    def launch(*names):
        return rec.launches([Path(k) for k in names],None,9322,True)
    assert list(launch("a","b")[0]) == ids
    for names in (("a",), ("b","a"), ("a","a"), ("incomplete",)):
        with pytest.raises(ValueError):
            launch(*names)


def test_separate_arm_bridge_collision_on_first_v4_step():
    forces = np.zeros((449,11,17))
    forces[440,9,2] = 2.   # intentional finger/roof
    forces[441,8,1] = .3   # palm
    forces[441,9,1] = .4   # same tick, different link
    forces[443,10,1] = .1
    prefix = rec.contacts(forces[1:441], 1)
    later = rec.contacts(forces[441:], 441)
    assert prefix["contact"] == 0
    assert later["arm_bridge_N"] == .4 and later["bridge_first_step"] == 441
    assert later["bridge_ticks"] == 2
    def row(i, stage, success):
        return dict(index=i, after_stacked=success,
                    **{"after_prefix_"+k:v for k,v in prefix.items()},
                    **{"after_v4_"+k:v for k,v in stage.items()})
    absent = rec.contacts(forces[:0],441)
    assert absent["arm_bridge_N"] is None and absent["contact"] is None
    summary = rec.safety([row(56,later,1), row(57,absent,0)],"after")
    assert summary["prefix"]["observed"] == 2
    assert summary["v4"]["observed"] == 1
    assert summary["v4"]["stacked_with_bridge_contact"] == [56]


def test_excludes_intended_grasp_and_counts_wall_table_self_and_forearm():
    f = np.zeros((2,11,17))
    f[:,9:11,2] = 10.
    assert not rec.contacts(f,1)["contact"]
    for k,target in enumerate([0,1,5,8,2], start=1):
        f[1,7,target] = k
    row = rec.contacts(f,1)
    assert [row[k+"_N"] for k in rec.HAZARDS] == [1,2,3,4,5]


def test_two_distinct_gates_and_grasp_or_release_metadata():
    row = dict(plan={"tilt_deg":6}, gate=dict(step=322,passed=False),
               reposition=dict(started=True,status="second_gate_cancel",
                               gate=dict(step=177,passed=True),trim=dict(lead_rad=.001)))
    a = rec.interventions(row)
    assert a["reposition_started"] and a["reposition_status"]=="second_gate_cancel"
    assert a["reposition_gate_step"]==177 and a["reposition_gate_passed"]==1
    assert a["gate_passed"]==0 and a["reposition_lead_mrad"]==1
    assert a["grasp_switches"] is None and a["delay_steps"] is None
    b = rec.interventions(dict(plan={},gate={},grasp_guard=dict(contour=True,narrow=False,switches=2),
                               place_delay=dict(applied=True,delay_steps=4)))
    assert b["reposition_gate_passed"] is None and b["gate_passed"] is None
    assert b["grasp_contour"] and not b["grasp_narrow"] and b["grasp_switches"]==2
    assert b["delay_applied"] and b["delay_steps"]==4


def test_different_pre_gate_commands_are_reported_not_dropped(monkeypatch):
    monkeypatch.setattr(rec.gate, "summarize", lambda rows:[r["index"] for r in rows])
    pairs = [dict(index=i,strict=strict,same_command_174=match)
             for i,(strict,match) in enumerate(((1,1),(0,1),(0,0)))]
    assert rec.prefix_strata(pairs)==dict(strict=[0],same_commands_different_state=[1],
                                         different_commands=[2])


def test_executed_switches_exclude_handoff_and_unexecuted_commands():
    actions = np.ones((445,8))
    actions[440:,7] = [-1,-1,1,-1,1]
    assert rec.v4_switches(actions[:440]) is None
    assert rec.v4_switches(actions[:441]) == 0
    assert rec.v4_switches(actions[:444]) == 2
    assert rec.v4_switches(actions) == 3


def test_reversed_failures_require_explicit_scope_seed_and_order(monkeypatch):
    ids = list(rec.REVERSE)

    def batch(root, kind, weight, **kw):
        return [dict(index=i, complete_launch=True, pilot_seed=kw["pilot_seed"], gate_trim=1)
                for i in ids]

    monkeypatch.setattr(rec.audit, "batch", batch)
    monkeypatch.setattr(rec.audit, "load", lambda p:dict(source_sha256={}, recovery=False))
    args = [Path("mock")], None, 9321, False
    assert list(rec.launches(*args, reverse_eight=True)[0]) == rec.REVERSE
    with pytest.raises(ValueError, match="all cases"):
        rec.launches(*args)
    with pytest.raises(ValueError, match="reversed"):
        rec.launches([Path("mock")], None, 9322, False, reverse_eight=True)
    with pytest.raises(ValueError, match="order"):
        rec.launches(*args, forward_eight=True)
    ids.reverse()
    assert list(rec.launches(*args, forward_eight=True)[0]) == ids
    with pytest.raises(ValueError, match="order"):
        rec.launches(*args, reverse_eight=True, forward_eight=True)
    with pytest.raises(ValueError, match="9321"):
        rec.launches([Path("mock")], None, 9323, False, forward_eight=True)
    with pytest.raises(ValueError, match="reversed"):
        rec.launches(*args, reverse_eight=True)


def test_force_evidence_counts_only_observed_phases_and_keeps_the_task_score():
    rows = []
    for i, passed, push, post, follow in [(1,1,1,0,0),(2,0,0,None,None),(3,1,0,1,1)]:
        rows.append(dict(index=i, after_stacked=passed, after_check_strict_clean_push_righted=push,
                         after_check_prefix_hazard_ticks=post or 0,
                         after_check_post_gate_hazard_ticks=post, after_check_post_gate_unreported_ticks=post,
                         after_check_v4_hazard_ticks=follow))
    metrics = rec.checked_contacts(rows, "after")
    assert metrics["prefix"] == dict(observed=3, flagged=[3])
    assert metrics["post_gate"] == metrics["v4"] == dict(observed=2, flagged=[3])
    assert metrics["post_gate_unreported"] == [3]
    assert metrics["stacked_without_flag"] == [1]
    assert sum(row["after_stacked"] for row in rows) == 2


def test_early_force_windows_keep_successes_and_distinct_denominators():
    cases = []
    for i, success in enumerate((True, False, True, False), start=1):
        row = {"index":i, "after_stacked":success}
        for j, phase in enumerate(("preclose_roof", "before_sustained_roof", "lift_bridge", "turn_bridge")):
            prefix = "after_v4_"+phase+"_"
            row[prefix+"samples"] = 12 if i <= j+1 else None
            row[prefix+"ticks"] = (2 if i != 3 else 0) if i <= j+1 else None
        cases.append(row)
    counts = rec.early_forces(cases, "after")
    assert counts["preclose_roof"] == dict(observed=1, cases=[1], stacked=[1])
    assert counts["lift_bridge"] == dict(observed=3, cases=[1,2], stacked=[1])
    assert counts["turn_bridge"] == dict(observed=4, cases=[1,2,4], stacked=[1])
    assert sum(r["after_stacked"] for r in cases) == 2
