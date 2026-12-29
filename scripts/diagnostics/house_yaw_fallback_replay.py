"""Replan 252 archived starts without reading success labels into the policy."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from scripts.diagnostics import house_yaw_fallback as retry
from scripts.diagnostics import house_yaw_seed_audit as seeds

audit, run, require = seeds.audit, seeds.run, seeds.require


def replay(root, model_dir):
    require(run.replay.digest(model_dir / "model.npz") == run.FROZEN[4][0], "frozen v4 model")
    model = run.student.VisualIL(model_dir, expected_version=4).model
    geometry, cfg = audit.constants()
    rows = []
    for group, seed in (("", 9317), *seeds.GROUPS):
        cases = list(run.reset.cases(seed))[:48]
        for mode, suffix in seeds.MODES:
            name = f"{group}d{suffix}" if group else f"yaw{suffix}48"
            folder = root / name
            data = json.loads((folder / "summary.json").read_bytes())
            if group:
                seeds.check_header(data, seed, mode)
            else:
                audit.sources(data["source_sha256"], mode)
                require(data["seed"] == 9317 and data["indices"] == list(range(48))
                        and data["mode"] == ("gt" if mode == "gt" else "rgb")
                        and data.get("estimator") == ("visible" if mode == "contour" else None), "pilot")
            require(data["model_sha256"] == run.FROZEN[4][0] and data["complete"]
                    and [r["episode"] for r in data["episodes"]] == data["indices"], "batch")
            for r in data["episodes"]:
                i = r["episode"]
                t = audit.verify_trace(folder, r)
                audit.verify_start(r, t, cases[i], geometry, cfg)
                start = r["start"]
                pose = run.from_state(start, geometry) if mode == "gt" else run.from_image(
                    t["start_front_rgb"], start["cameras"]["front"], visible=mode == "contour")
                old, before = run.make_plan(retry.original.plan, model, start["joint_pos"], pose)
                new, after = run.make_plan(retry.plan, model, start["joint_pos"], pose)
                audit.same(r["pose_input"], pose, "planner input")
                audit.same(r["plan"], before, "old plan")
                archived = t["commands"]
                require(archived.dtype == np.float32 and archived.shape == old.shape
                        and np.allclose(archived, old, atol=3e-6, rtol=0)
                        and np.array_equal(archived[:, 7], old[:, 7]), "stored command mismatch")
                same = np.array_equal(old, new)
                if before["ok"]:
                    require(same and before == after, "previously valid plan changed")
                require(np.array_equal(old[:, :6], new[:, :6]) and np.array_equal(old[:, 7], new[:, 7]),
                        "only joint seven may change")
                diff = np.flatnonzero(np.any(old != new, axis=1))
                extra = after.get("fallback", {})
                rows.append(dict(seed=seed, index=i, mode=mode, old_ok=int(before["ok"]),
                                 new_ok=int(after["ok"]), unchanged=int(same),
                                 archived_exact=int(np.array_equal(old, archived)),
                                 archive_delta_max_rad=float(np.max(abs(archived - old))),
                                 tested=extra.get("tested", 0), feasible=extra.get("feasible"),
                                 first_changed_row=int(diff[0]) if diff.size else None,
                                 old_turn_deg=before["turn_deg"], new_turn_deg=after["turn_deg"],
                                 old_margin_deg=before["min_margin_deg"], new_margin_deg=after["min_margin_deg"],
                                 peak_j7_rad_s=after["peak_rad_s"][6],
                                 old_sha256=run.evidence.sha256(old.tobytes()),
                                 new_sha256=run.evidence.sha256(new.tobytes())))
            print(name, len(data["episodes"]), "checked", flush=True)
    require(len(rows) == 252, "missing plans")
    return rows


def write(rows, path):
    with path.open("x", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    rows = replay(args.root, args.model_dir)
    write(rows, args.out)
    print({k: sum(r[k] for r in rows) for k in ("old_ok", "new_ok", "unchanged", "archived_exact")})


if __name__ == "__main__":
    main()
