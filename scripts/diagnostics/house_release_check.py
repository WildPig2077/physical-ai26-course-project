"""Offline V3/V4 release diagnostics. Repeat --reference-dir and --audit in the same order.

All windows are inclusive post-command physics steps at 60 Hz. Reported forces
are net normal loads at samples, not continuous separation or impact impulses.
RGB was verified by the supplied audit. This command rechecks traces and the
first RGB files without requiring full video archives on the analysis host.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.advanced.audit_house_visual_il import _verify_row, check, evaluation, evidence, summary
from scripts.advanced.verify_house_visual_il import FROZEN, verify_reference
from scripts.diagnostics.house_replay_data import CONTACTS


def reference_model(data):
    """Keep the original checkpoint fixed, accepting audited shared decoders too."""
    digest = data["model_sha256"]
    version = next((v for v in (3, 4) if FROZEN[v][0] == digest), None)
    check(version is not None, "Expected a frozen v3 or v4 checkpoint")
    verify_reference(data, version, digest)
    return f"v{version}"


def release_metrics(trace):
    step, action = trace["step"], trace["action"]
    loads, gap = trace["contacts"], trace["lowest_gap_m"]
    n = len(action)
    check(n >= 646 and np.array_equal(step, np.arange(n+1)) and float(trace["step_dt_s"]) == 1/60,
          "Incomplete 60 Hz trace")
    check(action.shape == (n, 8) and np.isfinite(action).all()
          and np.array_equal(action[:, 7], np.where((step[1:] >= 216) & (step[1:] < 641), -1, 1)),
          "Expected close at 216 and reopen at 641")
    check(trace["contact_order"].tolist() == list(CONTACTS) and loads.shape == (n+1, 7)
          and gap.shape == (n+1,) and np.isfinite(loads).all() and np.isfinite(gap).all()
          and (loads[:, 3:] >= 0).all(), "Missing measurements or different contact channels")
    roof, _, table, left, right, _, _ = loads.T
    # Separate a transition inside the window (including 219 -> 220) from
    # samples of any renewed load overlapping the window. Exclude initial rest.
    check(table[215] > 0, "No initial roof-table load before closing")
    renewed = (table > 0) & np.logical_or.accumulate((step >= 216) & (table <= 0))
    onset = renewed[220:266] & (table[219:265] <= 0)
    free = (left == 0) & (right == 0)
    unsupported = free & (table == 0) & (roof == 0)
    # No observed grip at the end of carrying, or never detached: leave the
    # event and both event-dependent measurements blank rather than assigning 0.
    released = np.flatnonzero((step >= 641) & free)
    k = int(released[0]) if not free[640] and released.size else None
    return dict(table_recontact_onsets_220_265=int(onset.sum()),
                table_recontact_steps_220_265=int(renewed[220:266].sum()),
                no_finger_no_support_steps_640_646=int(unsupported[640:647].sum()),
                detached_step=k, lowest_gap_at_detach_mm=None if k is None else float(gap[k])*1000,
                peak_roof_on_bridge_z_from_detach_N=None if k is None else float(roof[k:].max()))


def read_run(folder, audit_path, host):
    data = json.loads((folder/"summary.json").read_bytes())
    audit = json.loads(audit_path.read_bytes())
    cases, split = evidence.read_cases(evaluation.DEV)
    logs = [json.loads(line) for line in (folder/"rollout.jsonl").read_bytes().splitlines()]
    model = reference_model(data)
    check(audit["model_sha256"] == data["model_sha256"], "Frozen model or audit mismatch")
    check(data["complete"] and data["policy"] == audit["policy"] == "vision"
          and audit["inspected_all_rgb"] and audit["runtime_identified"]
          and data["cases_lf_sha256"] == split["cases_lf_sha256"] and data["seed"] == split["seed"]
          and data["planned_ids"] == [c["case_id"] for c in cases]
          and len(logs)-1 == data["valid_cases"] == audit["verified"] == len(cases) == 20
          and data["succeeded"] == audit["successes"] == sum(r["succeeded"] for r in data["episodes"]),
          "Incomplete development set or full RGB audit")
    settings = {k: data[k] for k in summary.PROTOCOL_KEYS}
    check(data["protocol_sha256"] == evidence.fingerprint({"settings": settings, "source": data["source_sha256"]})
          and logs[0]["protocol_sha256"] == data["protocol_sha256"], "Changed evaluation protocol")
    rows = []
    group = zip(cases, data["episodes"], audit["episodes"], logs[1:], strict=True)
    for i, (case, row, verified, log) in enumerate(group):
        # The shared verifier includes case order/seed, initial state, the
        # trace SHA-256, success timing, camera timestamps and contact results.
        checked = _verify_row(folder, data, row, case, log, i, trace_only=True)
        checked["frames_verified"] = 2*(row["steps"]//2+1)
        check(checked == verified, f"Different audit at {case['case_id']}")
        check(row["trace_file"] == f"ep{i:03d}.npz", "Unexpected trace name")
        with np.load(folder/row["trace_file"], allow_pickle=False) as trace:
            result = release_metrics(trace)
        rows.append(dict(host=host, model=model, case_id=case["case_id"], success=int(row["succeeded"]),
                         **result, trace_sha256=row["trace_sha256"]))
    check(audit["valid_steps"] == sum(r["steps"] for r in data["episodes"])
          and audit["unique_images_verified"] == sum(r["frames_verified"] for r in audit["episodes"]),
          "Audit totals mismatch")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference-dir", action="append", type=Path, required=True)
    parser.add_argument("--audit", action="append", type=Path, required=True)
    parser.add_argument("--host", action="append", choices=("local", "cloud"),
                        help="One label per run. Defaults to cloud under a cloud/ folder, otherwise local.")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    hosts = args.host or ["cloud" if d.parent.name == "cloud" else "local" for d in args.reference_dir]
    if not len(args.reference_dir) == len(args.audit) == len(hosts):
        parser.error("Supply one --audit per --reference-dir and an equal number of --host labels if used")
    rows = []
    for folder, audit, host in zip(args.reference_dir, args.audit, hosts, strict=True):
        batch = read_run(folder, audit, host)
        rows.extend(batch)
        print(host, batch[0]["model"], len(batch), "verified episodes")
    check(len({(r["host"], r["model"], r["case_id"]) for r in rows}) == len(rows), "Duplicate release cases")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
