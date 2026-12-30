"""CPU-only verifier of a frozen student split, including lossless RGB."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.advanced import eval_house_visual_il as evaluation
from scripts.advanced import house_assembly_evidence as evidence
from scripts.advanced import summarize_experiments as summary
from scripts.diagnostics.house_replay_data import CONTACTS, digest


def check(ok, message):
    if not ok:
        raise ValueError(message)


def verify_rgb(directory, row, frames):
    """Decode every unique frame, including the unconsumed terminal observation."""
    ep = row["episode"]
    names = evidence.CAMERAS
    check(row["rgb_file"] == f"ep{ep:03d}_rgb.npz", "wrong image archive name")
    counts = {name: int(frames[-1, i]) for i, name in enumerate(names)}
    check(counts == row["unique_frames"], "camera frame counts disagree")
    hashes = {name: hashlib.sha256() for name in names}
    with np.load(directory / row["rgb_file"], allow_pickle=False) as archive:
        expected = [f"{name}_{n:04d}" for n in range(1, max(counts.values())+1)
                    for name in names if n <= counts[name]]
        check(archive.files == expected, "missing, repeated, reordered or extra RGB frames")
        for key in expected:
            name, number = key.split("_")
            rgb = archive[key]
            check(rgb.dtype == np.uint8 and rgb.shape == (480, 640, 3), f"bad RGB frame {key}")
            hashes[name].update(rgb)
            if number == "0001":
                check(evidence.sha256(rgb.tobytes()) == row["start"]["cameras"][name]["rgb_sha256"],
                      f"{key} differs from first observation")
            if int(number) == counts[name]:
                with Image.open(directory / f"ep{ep:03d}_end_{name}.png") as image:
                    check(np.array_equal(rgb, np.asarray(image)), f"{key} differs from last observation")
    check({k: v.hexdigest() for k, v in hashes.items()} == row["rgb_stream_sha256"],
          "camera stream digest mismatch")
    return len(expected)


def _verify_row(directory, s, row, case, log, index, trace_only):
    check(row["case_id"] == case["case_id"] and row["episode"] == index, "changed case order")
    check(type(row["succeeded"]) is bool, "missing outcome")
    summary._check_episode(directory, s, row, case)
    start = row["start"]
    check(log["type"] == "episode" and log["episode"] == index and log["status"] == row["status"]
          and log["instruction"] == start["instruction"] and log["factors"]["object_position"] == start["object_position"]
          and log["factors"]["lighting"]["rect_light"] == start["lighting"], "rollout log mismatch")
    with np.load(directory / row["trace_file"], allow_pickle=False) as z:
        check(z["contact_order"].tolist() == list(CONTACTS), "unknown force order")
        check(z["contacts"].shape == (row["steps"]+1, len(CONTACTS)), "missing force sample")
        metrics = evaluation.contact_report(z["contacts"], z["warmup_contacts"], row["succeeded"])
        check(all(row[k] == value for k, value in metrics.items()), "incorrect support or wall summary")
        rejected = int(row["termination_reason"] == "invalid_policy_action")
        calls = np.arange(0, row["steps"]+rejected, s["action_horizon"])
        visual = np.array([0]) if s["policy"] == "vision" else calls
        check(np.array_equal(z["policy_call_step"], calls) and len(calls) == row["inferences"],
              "incorrect policy timing")
        check(np.array_equal(z["visual_inference_step"], visual) and len(visual) == row["visual_inferences"],
              "incorrect visual inference timing")
        frames = z["camera_frames"]
        check(np.array_equal(frames, np.tile((z["step"]//2+1)[:, None], (1, 2))), "shifted camera clock")
        images = 0 if trace_only else verify_rgb(directory, row, frames)
        return dict(case_id=row["case_id"], steps=row["steps"], frames_verified=images,
                    inferred_from_frames=frames[visual].tolist(), succeeded=row["succeeded"],
                    failure_mode=row["failure_mode"], **metrics)


def _check_split(s, cases_path):
    """Require an explicitly selected project split, including its exact order."""
    cases, split = evidence.read_cases(cases_path)
    name, _, frozen = summary._fixed_split(s)
    check(name == cases_path.name, "unrecognized frozen split")
    fields = ("cases_lf_sha256", "split_count", "seed", "split_task_id")
    check(all(s[k] == split[k] == frozen[k] for k in fields)
          and s["manifest_sha256"] == frozen["manifest_sha256"]
          and s["scene_seed"] == s["seed"] and s["planned_ids"] == [c["case_id"] for c in cases],
          "different split, seed or execution order")
    check(s["complete"] is True and len(s["episodes"]) == s["valid_cases"] == len(cases)
          and s["missing_cases"] == s["invalid_cases"] == 0, "incomplete fixed-split evidence")
    check(all(all(row.get(k) == value for k, value in case.items())
              for case, row in zip(cases, s["episodes"], strict=True)), "changed case list or order")
    return cases


def audit(directory, model_dir, trace_only=False, *, cases_path=evaluation.DEV):
    s = json.loads((directory / "summary.json").read_bytes())
    cases = _check_split(s, cases_path)
    check(s["policy"] in ("vision", "act") and s["task"] == evaluation.paired.TASK and s["num_envs"] == 1,
          "unexpected task or policy")
    check(s["actual_aa"] == 2 and s["requested_aa"] == "FXAA" and s["settle_steps"] == 30 and
          s["step_dt_s"] == s["physics_dt_s"] == 1/60 and s["episode_length_s"] == 20 and
          s["decimation"] == s["render_interval"] == s["num_start_renders"] == 1 and
          s["camera_period_s"] == {k: 1/30 for k in evidence.CAMERAS}, "scene or clock mismatch")
    check(s["action_horizon"] > 0 and (s["policy"] != "vision" or s["action_horizon"] == 1), "invalid horizon")
    check(s["rankable"] is False, "unexpected ranking flag")
    settings = {k: s[k] for k in summary.PROTOCOL_KEYS}
    check(s["protocol_sha256"] == evidence.fingerprint({"settings": settings, "source": s["source_sha256"]})
          and s["eval_sha256"] == s["source_sha256"]["eval_house_visual_il.py"], "protocol digest mismatch")
    files = evaluation.ACT_FILES if s["policy"] == "act" else ("model.npz",)
    model = {key: digest(model_dir / key) for key in files}
    check(model == s["model_files_sha256"] and model[files[0]] == s["model_sha256"], "checkpoint changed")
    logs = [json.loads(line) for line in (directory / "rollout.jsonl").read_bytes().splitlines()]
    check(len(logs) == len(cases)+1 and logs[0]["type"] == "header" and
          all(s[k] == v for k, v in logs[0].items() if k not in ("type", "version")), "wrong rollout log")
    records = []
    for index, (case, row, log) in enumerate(zip(cases, s["episodes"], logs[1:], strict=True)):
        try:
            records.append(_verify_row(directory, s, row, case, log, index, trace_only))
        except Exception as exc:
            raise ValueError(f"{case['case_id']}: {exc}") from exc
        print(f"verified {index+1}/{len(cases)}", flush=True)
    count = sum(r["succeeded"] for r in records)
    check(count == s["succeeded"] and math.isclose(s["success_rate"], count/len(records))
          and s["invalid_cases"] == s["missing_cases"] == 0, "incorrect outcome totals")
    return dict(policy=s["policy"], model_sha256=s["model_sha256"], rankable=False, verified=len(records),
                runtime_identified=summary._verified_runtime(s), inspected_all_rgb=not trace_only,
                unique_images_verified=sum(r["frames_verified"] for r in records), successes=count,
                successes_with_physical_support=sum(r["verified_physical_end"] for r in records),
                wall_cases=sum(r["peak_wall_N"] > 0 or r["warmup_wall_peak_N"] > 0 for r in records),
                valid_steps=sum(r["steps"] for r in records), episodes=records)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run-dir", required=True, type=Path)
    p.add_argument("--cases", type=Path, default=evaluation.DEV,
                   help="Frozen dev_cases.json (default) or heldout_cases.json used by the evaluator.")
    p.add_argument("--model-dir", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--trace-only", action="store_true", help="Skip bulky RGB archives. Still verify both first images.")
    args = p.parse_args()
    result = audit(args.run_dir, args.model_dir, args.trace_only, cases_path=args.cases)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf8") as f:
        json.dump(result, f, indent=2, allow_nan=False)
        f.write("\n")
    print({k:v for k,v in result.items() if k != "episodes"})


if __name__ == "__main__":
    main()
