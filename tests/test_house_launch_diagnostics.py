"""Test the postmortem boundary without Isaac Sim, models or private runs."""
import json

import numpy as np
import pytest

from scripts.analysis import house_launch_diagnostics as report


def launch(root, monkeypatch, *, failure=None, force=0., support=True):
    """Stand in for the strict verifier, keeping the file, hash and contact checks real."""
    sc = report.strict_contacts
    ids, originals = [56, 68], []
    (root/"trial.json").write_text(json.dumps(dict(indices=ids)))
    (root/"probe.json").write_text("{}")
    for i in ids:
        ep = root/f"ep{i:03d}"
        ep.mkdir()
        pair = np.zeros((441, 11, 17, 3))
        pair[200, 9, 2, 0] = 1.  # permitted active finger
        if i == 68:
            pair[220, 9, 1, 0] = force
        np.savez_compressed(ep/"trace.npz", step=np.arange(441), step_dt_s=1/60, sensor_names=sc.LINKS,
                            target_names=sc.TARGETS, contact_order=sc.CONTACTS, pair_N=pair,
                            contacts=np.zeros((441, 7)), roof_bridge_norm_N=np.zeros(441),
                            table_count=np.zeros((441, 2), int), table_patch=np.zeros((441, 2, 32, 8)))
        row = dict(index=i, stacked=True, steps=440, executed_followup=False, push_started=True, alarms=[],
                   gate=dict(step=174, passed=True), plan=dict(ok=True, active="left"), righting=dict(passed=True),
                   trace_sha256=report.rollout.digest(ep/"trace.npz"))
        (ep/"summary.json").write_text(json.dumps(row))
        originals.append(row)
    summary = dict(indices=ids, episodes=originals, protocol_sha256=report.rollout.digest(root/"trial.json"))
    (root/"summary.json").write_text(json.dumps(summary))
    (root/"episodes.jsonl").write_text("\n".join(map(json.dumps, originals)))
    calls = []

    def strict(directory, kind, weight, indices=None, **options):
        calls.append(indices)
        if failure and (not indices or 68 in indices):
            raise ValueError("vision ep068: "+failure) from ValueError(failure)
        return [dict(index=i, complete_launch=int(indices is None), stacked=1,
                     supported_30=int(i == 56 or support)) for i in indices or ids]

    monkeypatch.setattr(report.audit, "batch", strict)
    monkeypatch.setattr(report.audit, "load_side_model", lambda *_: None)
    monkeypatch.setattr(report.verify_saved, "verify", lambda *_: 20)
    return calls


def run(root, indices=(56, 68)):
    return report.diagnose(root, root/"model.npz", list(indices), pilot_seed=9318)


@pytest.mark.parametrize("indices", [[56], [68, 56], report.DEFAULT])
def test_no_subsets_or_reordering(tmp_path, monkeypatch, indices):
    calls = launch(tmp_path, monkeypatch)
    result = run(tmp_path, indices)
    assert not calls and not result["verified_launch"] and not result["accepted_success_count"]
    assert result["denominator"] == len(result["rows"]) == len(indices)


@pytest.mark.parametrize("file", ["summary.json", "episodes.jsonl", "probe.json", "trial.json"])
def test_missing_batch_artifact(tmp_path, monkeypatch, file):
    calls = launch(tmp_path, monkeypatch)
    (tmp_path/file).unlink()
    result = run(tmp_path)
    assert not calls and not result["accepted_success_count"]
    assert [r["status"] for r in result["rows"]] == ["missing", "missing"]


@pytest.mark.parametrize("fault, status", [("missing", "missing"), ("digest", "unverified")])
def test_damaged_evidence_precedes_physical_label(tmp_path, monkeypatch, fault, status):
    calls = launch(tmp_path, monkeypatch, failure=report.CLEARANCE)
    path = tmp_path/"ep068/trace.npz"
    if fault == "missing":
        path.unlink()
    else:
        path.write_bytes(b"broken")
    result = run(tmp_path)
    a, b = result["rows"]
    assert calls == [None, [56], [68]] and result["denominator"] == 2
    assert a["accepted_success"] and not a["complete_launch"]
    assert b["raw_stacked"] and not b["accepted_success"] and b["status"] == status
    assert "violations" not in b and not result["verified_launch"]


def test_contact_verdict_requires_measured_force(tmp_path, monkeypatch):
    launch(tmp_path, monkeypatch, failure="prefix collision", force=.25)
    result = run(tmp_path)
    a, b = result["rows"]
    assert a["no_hazard_success"] and b["status"] == "contact" and not b["accepted_success"]
    assert b["prefix_hazard_first"] == 220 and b["prefix_bridge_N"] == .25
    assert not result["strict_batch_pass"] and result["accepted_success_count"] == 1


def test_no_force_no_contact_attribution(tmp_path, monkeypatch):
    launch(tmp_path, monkeypatch, failure="prefix collision")
    result = run(tmp_path)
    assert result["rows"][1]["status"] == "unverified" and result["accepted_success_count"] == 1


def test_saved_evidence_can_fail_after_original_audit(tmp_path, monkeypatch):
    launch(tmp_path, monkeypatch)
    (tmp_path/"ep068/trace.npz").write_bytes(b"changed")
    result = run(tmp_path)
    assert result["strict_batch_pass"] and not result["verified_launch"]
    assert not any(r["complete_launch"] for r in result["rows"])
    assert result["accepted_success_count"] == 1


@pytest.mark.parametrize("force,support,scored,clean", [(0., False, 1, 1), (.25, True, 2, 1)])
def test_support_and_hazards_remain_distinct(tmp_path, monkeypatch, force, support, scored, clean):
    calls = launch(tmp_path, monkeypatch, force=force, support=support)
    result = run(tmp_path)
    assert calls == [None] and result["verified_launch"]
    assert result["accepted_success_count"] == scored and result["no_hazard_success_count"] == clean


def test_recompute_second_phase_and_gate_scope(monkeypatch):
    pose = dict(red_xy=[1., 1.], red_yaw_deg=0., green_xy=[0., 0.], green_yaw_deg=0.)
    slide = dict(estimate=pose, gate=dict(step=174))
    row = dict(input=pose, reposition=slide, plan=dict(ok=True), gate=dict(step=322))
    q = np.zeros((441, 3))
    q[:, 0] = .032129+.006
    q[:, 2] = report.push.p.TABLE+.030
    q[411:415, 0] = .032129+.004
    q[323, :2] = 1.  # permitted post-gate roof approach
    monkeypatch.setattr(report.push, "_hulls", lambda x: (None, (x[:, None, :],)))
    error, = report.violations(row, dict(joint_pos=q))
    assert error == dict(phase="push", target="bridge", limit_mm=5, minimum_mm=pytest.approx(4.),
                         link="leftfinger", step=411, ticks=4)
