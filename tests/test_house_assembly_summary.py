"""Reproducible synthetic runs over the frozen development IDs. No simulator."""

from __future__ import annotations

import copy
import json
import math
import runpy
import sys
from functools import lru_cache
from io import BytesIO
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from scripts.advanced import house_assembly_evidence as evidence
from scripts.advanced import summarize_experiments as summary
from test_house_assembly_paired import state


@lru_cache(maxsize=2)
def _png(value):
    image = Image.new("RGB", (640, 480))
    image.putpixel((0, 0), (value, 0, 0))
    buf = BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue(), evidence.sha256(image.tobytes())


def _measurements(n):
    m = {k: np.zeros(n+1, np.float32) for k in summary.SCALARS}
    m["span_offset_m"][:] = m["planar_error_m"][:] = .001
    m["finger_open_sum_m"][:] = .08
    m["tcp_clearance_m"][:] = .05
    m["up_offset_m"][:] = .036955
    return m


def _summary(path, label, mode):
    cases, split = evidence.read_cases(summary.SPLITS/"dev_cases.json")
    settings = dict(task="HCIS-HouseAssembly-SingleArm-v0", num_envs=1, step_dt_s=1/60, physics_dt_s=1/60,
                    decimation=1, render_interval=1, requested_aa="FXAA", actual_aa=2,
                    camera_period_s={k: 1/30 for k in evidence.CAMERAS}, num_start_renders=1,
                    episode_length_s=20, settle_steps=30, device="cuda:0", torch_version="test",
                    runtime=dict(host_card_sha256="d"*64, gpu_name="test", capability=[8, 9], cuda="test",
                                 isaaclab="test", isaacsim="test", lerobot="test"),
                    control="joint_position", solver_type=1, scene_seed=split["seed"])
    source = {k: "a"*64 for k in ("eval_house_assembly_paired.py", "house_assembly_evidence.py",
              "toy_blocks_metrics.py", "success.py", "startup.py", "house_assembly_env_cfg.py",
              "single_arm_franka_cfg.py")}
    model = {k: label.lower()*64 for k in ("model/model.safetensors", "model/config.json", "stats.npz")}
    rows = []
    for ep, case in enumerate(cases):
        seed = evidence.case_seed(split["seed"], case["case_id"])
        start = state(case, seed)
        start["joint_pos"][-2:] = [.04, .04]
        start["reset"]["joint_pos"] = start["joint_pos"].copy()
        start["warmup_action"] = [0.]*7+[1.]
        for name, camera in start["cameras"].items():
            different = label == "B" and ep == 0 and name == "front"
            png, camera["rgb_sha256"] = _png(2 if different else 1)
            (path / f"ep{ep:03d}_start_{name}.png").write_bytes(png)
        ok = ep in (0, 1, 2, 3 if label == "A" else 4)
        if mode == "timing":
            n = ([50, 70, 300, 50, 50] if label == "A" else [35, 70, 100, 50, 50])[ep] if ok else 1200
        else:
            n = 60 if ok else 1200
        t = np.arange(n+1)[:, None]/60
        amp = 2 if label == "A" else 3
        trace = dict(step=np.arange(n+1), episode_step=np.arange(n+1)+5, action=np.zeros((n, 8)),
                     camera_order=evidence.CAMERAS, camera_frames=np.tile(np.arange(n+1)[:, None]//2+1, (1, 2)),
                     joint_pos=np.tile(amp*t**3/6, (1, 9)), joint_vel=np.tile((7-amp)*t**2/2, (1, 9)))
        trace["joint_pos"][:, 7:9] = .04
        trace["joint_vel"][:, 7:9] = 0.
        trace.update(_measurements(n))
        trace["red_speed_m_s"][:n+1-30 if ok else n+1] = .025
        for name in ("red", "green"):
            trace[f"{name}_position"] = np.tile(start["object_position"][name + "_block"], (n+1, 1))
            trace[f"{name}_quat_wxyz"] = np.tile([1, 0, 0, 0], (n+1, 1))
        events, failure = evidence.events(trace, .065, ok)
        f = path / f"ep{ep:03d}.npz"
        np.savez_compressed(f, **trace, case_id=case["case_id"], case_seed=seed, step_dt_s=1/60)
        rows.append(dict(
            case_id=case["case_id"], episode=ep, category=case["category"], case_seed=seed,
            start=start, start_sha256=evidence.validate_start(start, case, seed),
            succeeded=ok, status="succeeded" if ok else "failed", termination_reason="sustained_stack" if ok else "timeout",
            first_success_step=n if ok else None, steps=n, total_sim_time_s=(n+5)/60, inferences=math.ceil(n/20),
            trace_file=f.name, trace_sha256=evidence.sha256(f.read_bytes()), events=events, failure_mode=failure,
            planar_error_mm=1.0, span_offset_mm=1.0, thick_offset_mm=0., up_offset_mm=36.955, support_gap_mm=0.,
            green_tilt_deg=0., red_tilt_deg=0., yaw_align_deg=0.,
            **evidence.score_trace(trace, 1/60, ok),
        ))
    obj = dict(
        **split, **settings, eval_sha256=source["eval_house_assembly_paired.py"], source_sha256=source,
        protocol_sha256=evidence.fingerprint({"settings": settings, "source": source}),
        model_files_sha256=model, model_sha256=model["model/model.safetensors"], action_horizon=20,
        planned_ids=[c["case_id"] for c in cases], **evidence.aggregate(rows, 20, 20),
        episodes=rows if label == "A" else rows[::-1],
    )
    (path / "summary.json").write_text(json.dumps(obj))
    return obj


@pytest.fixture
def runs(tmp_path):
    paths = [tmp_path/"A", tmp_path/"B"]
    for path in paths:
        path.mkdir()
        _summary(path, path.name, "timing")
    return paths


def test_paired_time_is_median_of_differences_with_reordered_ids(runs, tmp_path):
    obj = summary.report([(p.name, p) for p in runs])
    result, = obj["comparisons"]
    assert result["complete"] and result["winner"] == "B"
    assert (result["P"], result["SS"], result["SF"], result["FS"], result["FF"]) == (20, 3, 1, 1, 15)
    assert result["first_frame_differences"] == 1
    assert result["deltas"]["completion_time_s"] == {"n": 3, "median": pytest.approx(.25)}
    assert result["deltas"]["rms_jerk_rad_s3"]["median"] == pytest.approx(1)
    assert result["deltas"]["cum_jerk_rad_s2"]["n"] == 3
    summary.write_markdown_summary(obj, tmp_path/"summary.md")
    assert "20/20" in (tmp_path/"summary.md").read_text("utf-8")


@pytest.mark.parametrize("change", ["planned_order", "execution_order", "renderer"])
def test_rank_requires_the_frozen_execution_order_and_sensor_protocol(runs, change):
    path = runs[0] / "summary.json"
    obj = json.loads(path.read_bytes())
    if change == "planned_order":
        obj["planned_ids"].reverse()
    elif change == "execution_order":
        a, b = obj["episodes"][:2]
        a["episode"], b["episode"] = b["episode"], a["episode"]
    else:
        obj["actual_aa"] = 3
        obj["protocol_sha256"] = evidence.fingerprint(
            {"settings": {k: obj[k] for k in summary.PROTOCOL_KEYS}, "source": obj["source_sha256"]}
        )
    path.write_text(json.dumps(obj))
    result = summary.report([(p.name, p) for p in runs])
    assert not result["comparisons"][0]["rankable"]
    issue = "camera protocol" if change == "renderer" else "execution order"
    assert any(issue in msg for msg in result["runs"][0]["issues"])


def test_smoothness_tie_break_uses_measured_angle_not_velocity(tmp_path):
    runs = []
    for name in ("A", "B"):
        path = tmp_path/name
        path.mkdir()
        _summary(path, name, "jerk")
        runs.append((name, path))
    result, = summary.report(runs)["comparisons"]
    assert result["deltas"]["completion_time_s"]["median"] == 0
    assert result["deltas"]["rms_jerk_rad_s3"]["median"] > 0
    assert result["deltas"]["cum_jerk_rad_s2"]["median"] < 0
    assert result["winner"] == "A" and result["rule"] == "cum_jerk_rad_s2"


@pytest.mark.parametrize("bad", [
    "missing", "duplicate", "partial", "protocol", "split", "start", "action", "clock", "trace", "time", "jerk",
    "camera", "model", "short", "rate", "different_card", "missing_card", "legacy", "inferences",
])
def test_incomplete_pairs_do_not_rank(runs, bad):
    a, b = runs
    path = b/"summary.json"
    s = json.loads(path.read_bytes())
    row = s["episodes"][-1]
    if bad == "missing":
        s["episodes"].pop()
    elif bad == "duplicate":
        s["episodes"][0] = copy.deepcopy(row)
    elif bad == "partial":
        s["complete"] = False
    elif bad == "short":
        s["episode_length_s"] = 0.5
        s["protocol_sha256"] = evidence.fingerprint({"settings": {k:s[k] for k in summary.PROTOCOL_KEYS},
                                                    "source": s["source_sha256"]})
    elif bad == "rate":
        s["success_rate"] = 1.0
    elif bad == "model":
        del s["model_files_sha256"]["stats.npz"]
    elif bad == "inferences":
        row["inferences"] += 1
    elif bad in ("different_card", "missing_card", "legacy"):
        if bad == "legacy":
            del s["runtime"]
        else:
            s["runtime"]["host_card_sha256"] = "e"*64 if bad == "different_card" else None
        settings = {k: s[k] for k in summary.PROTOCOL_KEYS if k in s}
        s["protocol_sha256"] = evidence.fingerprint({"settings": settings, "source": s["source_sha256"]})
    elif bad == "protocol":
        s["solver_type"] = 0
        s["protocol_sha256"] = evidence.fingerprint({"settings": {k:s[k] for k in summary.PROTOCOL_KEYS},
                                                    "source": s["source_sha256"]})
    elif bad == "split":
        s["cases_sha256"] = "0"*64
    elif bad == "start":
        row["start"]["object_ang_vel"]["green_block"][1] += .001
        case = evidence.read_cases(summary.SPLITS/"dev_cases.json")[0][0]
        row["start_sha256"] = evidence.validate_start(row["start"], case, row["case_seed"])
    elif bad == "action":
        row["start"]["warmup_action"][7] = -1.
    elif bad == "clock":
        s["step_dt_s"] = 1/120
    elif bad == "trace":
        (b / row["trace_file"]).write_bytes(b"damaged")
    elif bad == "camera":
        npz = b / row["trace_file"]
        with np.load(npz, allow_pickle=False) as f:
            data = dict(f)
        data["camera_frames"][-1, 1] -= 1
        np.savez_compressed(npz, **data)
        row["trace_sha256"] = evidence.sha256(npz.read_bytes())
    elif bad == "time":
        row["completion_time_s"] += .01
    else:
        row["cum_jerk_rad_s2"] = None
    path.write_text(json.dumps(s))
    pair, = summary.report([("A",a), ("B",b)])["comparisons"]
    assert not pair["complete"] and not pair["winner"] and pair["rule"] == "diagnostic only"
    if bad == "start":
        assert pair["P"] == 19 and "initial state mismatch" in str(pair["issues"])
    if bad in ("protocol", "different_card", "missing_card", "legacy"):
        assert pair["P"] == 0
    if bad == "camera":
        assert pair["P"] == 19


def test_decision_prioritizes_success_then_time_with_one_tick_margin():
    a = dict(label="A", step_dt_s=1/60)
    b = dict(label="B", step_dt_s=1/60)
    difference = dict(completion_time_s={"median": .25}, cum_jerk_rad_s2={"median": -2.})
    assert summary._decision(a, b, dict(SS=1, SF=3, FS=2), difference)[0] == "A"
    assert summary._decision(a, b, dict(SS=0, SF=2, FS=2), {}) == (None, "no shared success")
    difference["completion_time_s"]["median"] = 1/60
    assert summary._decision(a, b, dict(SS=1, SF=2, FS=2), difference) == ("A", "cum_jerk_rad_s2")


def test_only_one_variable_may_change_and_heldout_horizon_is_frozen(runs):
    a, b = [summary.audit_run(p.name, p) for p in runs]
    pair = summary.compare(a, b)
    assert pair["comparison"] == "model" and pair["rankable"] and pair["winner"] == "B"
    b["action_horizon"] = 1
    pair = summary.compare(a, b)
    assert pair["comparison"] == "confounded" and pair["winner"] is None and not pair["rankable"]
    b["bundle_sha256"] = a["bundle_sha256"]
    pair = summary.compare(a, b)
    assert pair["comparison"] == "horizon" and pair["rankable"] and pair["winner"] == "B"
    a["split"] = b["split"] = "heldout_cases.json"
    pair = summary.compare(a, b)
    assert pair["comparison"] == "horizon" and pair["winner"] is None and not pair["rankable"]
    b["action_horizon"] = a["action_horizon"]
    pair = summary.compare(a, b)
    assert pair["comparison"] == "repeatability" and pair["winner"] is None and not pair["rankable"]
    assert pair["complete"] and pair["P"] == 20 and pair["rule"] == "repeatability only"


@pytest.mark.parametrize("n", [0, 20])
def test_rejected_policy_output_is_a_verified_failure_only_with_complete_prefix(runs, n):
    p = runs[0]
    path = p / "summary.json"
    data = json.loads(path.read_bytes())
    row = data["episodes"][-1]
    npz = p / row["trace_file"]
    with np.load(npz, allow_pickle=False) as f:
        trace = {k: f[k] if not f[k].ndim or k == "camera_order" else f[k][:n+int(k != "action")] for k in f}
    trace["rejected_nonfinite"] = np.arange(8) == 6
    np.savez_compressed(npz, **trace)
    row.update(termination_reason="invalid_policy_action", failure_mode="invalid_policy_action",
               rejected_command_step=n+1, rejected_channels=[6], steps=n, inferences=math.ceil((n+1)/20),
               total_sim_time_s=(n+5)/60, trace_sha256=evidence.sha256(npz.read_bytes()),
               events=evidence.events(trace, .065, False)[0])
    path.write_text(json.dumps(data))
    verified = summary.audit_run("A", p)
    assert verified["complete"] and verified["failure_modes"]["invalid_policy_action"] == 1
    assert verified["overall"]["total"] == 20 and verified["invalid"] == 0
    row["rejected_channels"] = [1]
    path.write_text(json.dumps(data))
    rejected = summary.audit_run("A", p)
    assert not rejected["complete"] and rejected["overall"]["total"] == 19 and rejected["unverified"] == 1


def test_first_sustained_stack_ignores_start_and_restarts_after_an_interruption():
    m = _measurements(29)
    assert summary._first_success(m, 30) is None
    m = _measurements(68)
    assert summary._first_success(m, 30) == 30
    m["green_speed_m_s"][30] = .015
    assert summary._first_success(m, 30) == 60
    m["lowest_gap_m"][60] = -.0011
    assert summary._first_success(m, 30) is None


def test_offline_measurements_match_actual_torch_rule_at_every_boundary(monkeypatch):
    torch = pytest.importorskip("torch")
    # The online predicate accepts computed measurements and never calls the
    # simulator's quaternion utility on this path.
    monkeypatch.setitem(sys.modules, "isaaclab.utils.math", SimpleNamespace(quat_apply=None))
    module = runpy.run_path(str(summary.SPLITS.parents[2] /
                               "packages/simulator/src/simulator/tasks/house_assembly/success.py"))
    bounds = [
        ("span_offset_m", .015), ("span_offset_m", -.015), ("thick_offset_m", .012),
        ("thick_offset_m", -.012), ("up_offset_m", .030955), ("up_offset_m", .044955),
        ("support_gap_m", .001), ("lowest_gap_m", -.001), ("green_tilt_deg", 10.),
        ("red_tilt_deg", 10.), ("yaw_align_deg", 15.), ("green_speed_m_s", .015),
        ("red_speed_m_s", .015), ("tcp_clearance_m", .04), ("finger_open_sum_m", .065),
    ]
    m = _measurements(3*len(bounds)-1)
    for i, (key, threshold) in enumerate(bounds):
        x = np.float32(threshold)
        m[key][i*3:i*3+3] = [np.nextafter(x, np.float32(-np.inf)), x, np.nextafter(x, np.float32(np.inf))]
    online = {k: torch.from_numpy(v) for k, v in m.items()}
    online["measurement_valid"] = torch.ones(3*len(bounds), dtype=torch.bool)
    expected = module["house_stacked_instant"](None, metrics=online).numpy()
    np.testing.assert_array_equal(summary._stacked(m), expected)
    assert 0 < expected.sum() < len(expected) and module["DEFAULT_SETTLE_STEPS"] == 30


def test_forged_success_with_recomputed_jerk_is_not_a_verified_case(tmp_path):
    s = _summary(tmp_path, "A", "jerk")
    row = s["episodes"][-1]
    with np.load(tmp_path/row["trace_file"], allow_pickle=False) as arrays:
        trace = dict(arrays)
    row.update(status="succeeded", succeeded=True, termination_reason="sustained_stack",
               failure_mode=None, first_success_step=row["steps"])
    row["events"]["first_sustained"] = row["steps"]
    row.update(evidence.score_trace(trace, 1/60, True))
    s.update(evidence.aggregate(s["episodes"], 20, 20))
    (tmp_path/"summary.json").write_text(json.dumps(s))
    run = summary.audit_run("A", tmp_path)
    assert not run["complete"] and run["verified"] == 19 and run["overall"]["succeeded"] == 4
    assert "first sustained stack" in str(run["issues"])


def test_missing_or_altered_success_evidence_is_rejected_even_after_rehash(tmp_path):
    s = _summary(tmp_path, "A", "jerk")
    row = s["episodes"][0]
    path = tmp_path/row["trace_file"]
    case = evidence.read_cases(summary.SPLITS/"dev_cases.json")[0][0]
    with np.load(path, allow_pickle=False) as f:
        original = dict(f)

    def rejected(changed):
        np.savez_compressed(path, **changed)
        row["trace_sha256"] = evidence.sha256(path.read_bytes())
        with pytest.raises((KeyError, ValueError)):
            summary._check_episode(tmp_path, s, row, case)

    for key in summary.SCALARS:
        rejected({k: v for k, v in original.items() if k != key})
    for key in summary.SCALARS:
        changed = original[key].copy()
        changed[0] = np.nan
        rejected(dict(original, **{key: changed}))
    rejected(dict(original, tcp_clearance_m=original["tcp_clearance_m"][:-1]))
    rejected(dict(original, green_quat_wxyz=original["green_quat_wxyz"]*2))
    rejected(dict(original, finger_open_sum_m=np.full(61, .075)))
    # Success reached earlier than reported, or no release by the cutoff.
    rejected(dict(original, red_speed_m_s=np.zeros(61)))
    rejected(dict(original, tcp_clearance_m=np.zeros(61)))


def test_both_start_png_files_are_bound_to_the_decoded_pixels(tmp_path):
    s = _summary(tmp_path, "A", "jerk")
    row = s["episodes"][0]
    case = evidence.read_cases(summary.SPLITS/"dev_cases.json")[0][0]
    for name in evidence.CAMERAS:
        path = tmp_path/f"ep000_start_{name}.png"
        path.write_bytes(_png(2)[0])
        with pytest.raises(ValueError, match="initial RGB"):
            summary._check_episode(tmp_path, s, row, case)
        path.unlink()
        with pytest.raises(FileNotFoundError):
            summary._check_episode(tmp_path, s, row, case)
        path.write_bytes(_png(1)[0])


def test_legacy_smoke_display_not_eligible_for_ranking(tmp_path):
    old = dict(episodes=[dict(episode=0, case_id="stale", category="in_dist_right", succeeded=False)])
    (tmp_path/"summary.json").write_text(json.dumps(old))
    result = summary.report([("short",tmp_path)])
    assert not result["runs"][0]["complete"]
    assert result["runs"][0]["by_category"]["gap_closure_left"]["rate"] is None
    summary.write_markdown_summary(result, tmp_path/"summary.md")
    text = (tmp_path/"summary.md").read_text("utf-8")
    assert "N/A" in text and "0/1 (0.0%)" in text and "Incomplete" in text
