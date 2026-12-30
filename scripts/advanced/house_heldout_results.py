"""Verify the frozen 55-demo VisualIL v4 held-out run and both coverage axes.

Run with python -m scripts.advanced.house_heldout_results after store.py verify
and compare. Only complete, ordered batches are accepted. This is descriptive
single-policy evidence. It never changes policy, physics, ranking or scoring.
"""
from __future__ import annotations

import argparse
import csv
import json
from decimal import Decimal
from pathlib import Path
from statistics import median

import numpy as np
from PIL import Image

from scripts.advanced import audit_house_visual_il as audit_il
from scripts.advanced import verify_house_visual_il as model_check
from scripts.advanced.audit_house_visual_il import check, digest, evidence
from scripts.diagnostics.house_replay_data import stacked

HELDOUT = audit_il.evaluation.DEV.with_name("heldout_cases.json")
DATA_HASH = "9b5e350873915274a8c64064347336c949ab22b88a05952a4c3a44a8a1d77167"
AXES = ("object_pose", "relative_pose")
BLOCKS = ("green_block", "red_block")
KEYS = (*BLOCKS, "relative_pose")


def _cell(value, bounds, size):
    """Recalculate from measurements independently of RDF. Include the outer edge."""
    low, high = map(lambda x: Decimal(str(x)), bounds)
    if not low <= value <= high:
        return None
    return min(size-1, int((value-low)*size/(high-low)))


def _cells(position, grids):
    green, red = [[Decimal(str(v)) for v in position[k][:2]] for k in BLOCKS]
    points = (green, red, [r-g for r, g in zip(red, green, strict=True)])
    for grid, point in zip(grids, points, strict=True):
        prefix = "d" if "dx_range" in grid else ""
        x = _cell(point[0], grid[prefix+"x_range"], 4)
        y = _cell(point[1], grid[prefix+"y_range"], 2)
        yield None if x is None or y is None else (y, x)


def verify_training(dataset, validation):
    """Require the frozen dataset and recompute all 24 cell counts from frame zero."""
    import pyarrow.parquet as parquet

    path = dataset/"data/chunk-000/file-000.parquet"
    check(list((dataset/"data").rglob("*.parquet")) == [path] and digest(path) == DATA_HASH,
          "different training data")
    checks = validation["checks"]
    check([c["spec"] for c in checks] == list(AXES)
          and all(c["num_episodes"] == 55 and not c["errors"] and not c["warnings"]
                  and len(c["axes"]) == 1 and c["axes"][0]["axis"] == c["spec"] for c in checks),
          "invalid coverage inputs")
    grids = [grid for c in checks for grid in c["axes"][0]["coverage"]]
    green, red, relative = grids
    check((green["object_name"], red["object_name"]) == BLOCKS
          and (relative["target_object"], relative["source_object"]) == BLOCKS
          and all(g["x_range"] == [3.22, 3.50] and g["y_range"] == [.78, .94] for g in (green, red))
          and relative["dx_range"] == [-.24, .24] and relative["dy_range"] == [-.16, .16]
          and [g["min_episodes_per_cell"] for g in grids] == [4, 4, 6], "different ontology grids")
    data = parquet.read_table(path, columns=[
        "episode_index", "frame_index", *("object_position."+name for name in BLOCKS)
    ])
    first = data.filter(data["frame_index"].to_numpy() == 0).to_pylist()
    check(len(data) == 55*775 and len(first) == 55 and {p["episode_index"] for p in first} == set(range(55)),
          "incomplete demonstration frames")
    counts = np.zeros((3, 2, 4), dtype=int)
    for sample in first:
        pos = {k: sample["object_position."+k] for k in BLOCKS}
        for k, cell in enumerate(_cells(pos, grids)):
            if cell is not None:
                counts[k][cell] += 1
    check(all(np.array_equal(g["counts"], actual) for g, actual in zip(grids, counts, strict=True)),
          "training grid mismatch")
    violations = [int(np.sum(n < g["min_episodes_per_cell"])) for g, n in zip(grids, counts, strict=True)]
    check(validation["passed"] is (not any(violations))
          and [len(c["violations"]) for c in checks] == [sum(violations[:2]), violations[2]]
          and all(c["passed"] is (not c["violations"]) for c in checks), "wrong coverage verdict")
    return grids


def coverage_flags(row, grids):
    """Use the measured post-warmup root positions, never case labels or final poses."""
    cells = _cells(row["start"]["object_position"], grids)
    hits = [cell is not None and grid["counts"][cell[0]][cell[1]] >= grid["min_episodes_per_cell"]
            for grid, cell in zip(grids, cells, strict=True)]
    return dict(zip(KEYS, hits, strict=True), object_pose=all(hits[:2]), both=all(hits), outside=not all(hits))


def _totals(rows):
    ok = sum(r["succeeded"] for r in rows)
    return dict(total=len(rows), succeeded=ok, rate=ok/len(rows) if rows else None)


def coverage_check(comparison, episodes, flags):
    """Confirm aggregate counts and the exact covered episode set for each axis."""
    check(len(episodes) == len(flags) and comparison["passed"] is True, "missing coverage")
    axes = comparison["comparisons"]
    combined, = comparison["combined"]
    check([a["spec"] for a in axes] == list(AXES) and combined["axes"] == list(AXES)
          and combined["specs"] == list(AXES) and not combined["skipped"], "missing ontology axis")
    results = {k: _totals([r for r, flag in zip(episodes, flags, strict=True) if flag[k]])
               for k in (*KEYS, "object_pose", "both", "outside")}
    for key, result in zip((*AXES, "both"), (*axes, combined), strict=True):
        expected = [i for i, flag in enumerate(flags) if flag[key]]
        check(result["runs"] == len(episodes) and result["successes"] == _totals(episodes)["succeeded"]
              and result["runs_in_distribution"] == len(expected)
              and result["successes_in_distribution"] == results[key]["succeeded"]
              and sorted(result["inside_runs"]) == expected
              and result["fully_covered"] is (len(expected) == len(episodes)), "different "+key+" coverage")
        if key != "both":
            axis, = result["axes"]
            check(not result["aborted"] and not result["errors"] and not axis["errors"] and axis["axis"] == key
                  and axis["run_covered"] == {str(i): flag[key] for i, flag in enumerate(flags)},
                  "different or incomplete per-case coverage")
    return results


def _terminal(t):
    """Diagnose the last 30 physics steps. Never score from a modified signal."""
    tail = {k: v[-30:] for k, v in t.items() if v.ndim and len(v) == len(t["step"])}
    red, green = tail["red_speed_m_s"], tail["green_speed_m_s"]
    no_speed = dict(tail, red_speed_m_s=np.zeros_like(red), green_speed_m_s=np.zeros_like(green))
    return dict(
        red_speed_peak_mm_s=float(red.max())*1000, red_speed_violations=int((red >= .015).sum()),
        green_speed_peak_mm_s=float(green.max())*1000, green_speed_violations=int((green >= .015).sum()),
        other_violations=int((~stacked(no_speed)).sum()), instant_pass_steps=int(stacked(tail).sum()),
    )


def _detail(folder, row, flags, policy):
    with Image.open(folder/f"ep{row['episode']:03d}_start_front.png") as im:
        image = np.array(im)
    with np.load(folder/row["trace_file"], allow_pickle=False) as f:
        trace = dict(f)
    commands = model_check.compare_commands(policy, image, trace["joint_pos"][0], trace["action"])
    keys = ("episode", "case_id", "category", "case_seed", "succeeded", "termination_reason", "steps",
            "completion_time_s", "cum_jerk_rad_s2", "rms_jerk_rad_s3", "planar_error_mm",
            "last_terminal_support_steps", "verified_physical_end", "action_wall_steps", "warmup_wall_peak_N",
            "trace_sha256", "start_sha256")
    return dict(
        **{k: row[k] for k in keys}, **flags, **_terminal(trace),
        actions_sha256=commands["actions_sha256"], max_command_error=commands["max_abs_error"],
        exact_commands=commands["exact"], front_sha256=row["rgb_stream_sha256"]["front"],
        wrist_sha256=row["rgb_stream_sha256"]["wrist"],
    )


def summarize(run_dir, model_dir, dataset, verify, compare):
    summary_path, rollout = run_dir/"summary.json", run_dir/"rollout.jsonl"
    s = json.loads(summary_path.read_bytes())
    audit_il._check_split(s, HELDOUT)
    check(s["policy"] == "vision" and s["model_sha256"] == model_check.FROZEN[4][0]
          and s["action_horizon"] == 1 and s["control"] == "joint_position", "not the frozen v4 policy")
    model_check.verify_reference(s, 4, digest(model_dir/"model.npz"))
    episodes = s["episodes"]
    expected = evidence.aggregate(episodes, 30, 30)
    check(all(s[k] == value for k, value in expected.items()), "inconsistent summary aggregates")
    grids = verify_training(dataset, json.loads(verify.read_bytes()))
    flags = [coverage_flags(row, grids) for row in episodes]
    coverage = coverage_check(json.loads(compare.read_bytes()), episodes, flags)
    audit = audit_il.audit(run_dir, model_dir, cases_path=HELDOUT)
    check(audit["verified"] == 30 and audit["runtime_identified"] and audit["inspected_all_rgb"],
          "missing physical evidence")
    policy = model_check.student.VisualIL(model_dir, expected_version=4)
    details = [_detail(run_dir, row, flag, policy) for row, flag in zip(episodes, flags, strict=True)]
    ok = [r for r in details if r["succeeded"]]

    def middle(key):
        return median(r[key] for r in ok) if ok else None

    return dict(
        complete=True, verified=audit["verified"], rankable=False, valid_cases=s["valid_cases"],
        invalid_cases=s["invalid_cases"], missing_cases=s["missing_cases"], inspected_all_rgb=True,
        eval_sha256=s["eval_sha256"], policy_source_sha256=s["policy_source_sha256"]["house_visual_il.py"],
        audit_sha256=digest(Path(audit_il.__file__)), results_sha256=digest(Path(__file__)),
        cases_sha256=s["cases_sha256"], model_sha256=s["model_sha256"], protocol_sha256=s["protocol_sha256"],
        summary_sha256=digest(summary_path), rollout_sha256=digest(rollout),
        verify_sha256=digest(verify), compare_sha256=digest(compare), train_parquet_sha256=DATA_HASH,
        seed=s["seed"], succeeded=len(ok), success_rate=s["success_rate"],
        trace_count=len(details), rgb_frames=audit["unique_images_verified"], total_steps=audit["valid_steps"],
        commands_identical_cases=sum(r["exact_commands"] for r in details),
        max_command_error=max(r["max_command_error"] for r in details),
        support_30=sum(r["last_terminal_support_steps"] == 30 for r in details),
        verified_physical_end=audit["successes_with_physical_support"], wall_cases=audit["wall_cases"],
        median_completion_time_s=middle("completion_time_s"), median_cum_jerk_rad_s2=middle("cum_jerk_rad_s2"),
        median_rms_jerk_rad_s3=middle("rms_jerk_rad_s3"), median_planar_error_mm=middle("planar_error_mm"),
        categories=expected["by_category"], coverage=coverage,
        timeout_cases=[r["case_id"] for r in details if r["termination_reason"] == "timeout"],
        failure_modes=expected["failure_modes"],
    ), details


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("run-dir", "model-dir", "dataset", "verify", "compare", "out-dir"):
        parser.add_argument("--"+key, type=Path, required=True)
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    report = args.out_dir / "audit.json"
    csv_path = args.out_dir / "episodes.csv"
    if report.exists() or csv_path.exists():
        parser.error("Choose a fresh destination")
    result, details = summarize(args.run_dir, args.model_dir, args.dataset, args.verify, args.compare)
    with csv_path.open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(details[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(details)
    result["episodes_csv_sha256"] = digest(csv_path)
    output = json.dumps(result, indent=2, allow_nan=False)
    with report.open("x", encoding="utf-8") as f:
        f.write(output+"\n")
    print(output)


if __name__ == "__main__":
    main()
