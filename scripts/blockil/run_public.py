"""Run a local BlockIL adapter without editing the course task or rollout source."""

import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TASK = ROOT / "eval/toy_blocks_collection_eval.py"
ROLLOUT = ROOT / "scripts/rollout.py"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bind_policy(source, *, zero_xy=False):
    """Bind the RGB policy without touching task or termination logic."""
    start = "    policy = LeRobotSyncPolicy("
    end = "    rate_limiter = RateLimiter("
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Review the course loader before using this rollout version")
    a = source.index(start)
    b = source.index(end, a)
    option = ", zero_xy=True" if zero_xy else ""
    source = (
        source[:a]
        + "    from visual_adapter import VisualAdapter\n"
        + f"    policy = VisualAdapter(args_cli.policy_checkpoint_path, camera_infos, args_cli.device{option})\n\n"
        + source[b:]
    )
    if source.count("POLICY_TYPES = [") != 1:
        raise ValueError("Review the supported policy list")
    return source.replace("POLICY_TYPES = [", 'POLICY_TYPES = ["local-visual-il",')


def instrument(source, *, zero_xy=False):
    """Change only the policy binding and add passive timing hooks in a copy."""
    source = bind_policy(source, zero_xy=zero_xy)
    hooks = [
        ("        policy.reset()\n        controller.reset()",
         "        from observe import Observer\n        observer=Observer(episodes_done,batch)\n"),
        ("                obs_dict, _, reset_terminated, reset_time_outs, _ = env.step(actions)",
         "                observer.before(env,policy_obs_dict,actions,done_mask)\n"),
        ("        for e in range(batch):\n            status =",
         "        observer.finish(done_mask,success_mask)\n"),
    ]
    for anchor, addition in hooks:
        if source.count(anchor) != 1:
            raise ValueError(f"Expected exactly one course hook at {anchor!r}")
        source = source.replace(anchor, addition + anchor)
    return source


def read_rows(path):
    return [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines()]


def summarize(folder, seed, n, task_hash):
    log, = (folder / "outputs/rollout").glob("*.jsonl")
    header, *rows = read_rows(log)
    steps = read_rows(folder / "steps.jsonl")
    if (
        header["eval_sha256"] != task_hash
        or header["episode_length_s"] != 60
        or header["seed"] != seed
        or header["num_envs"] != n
        or len(rows) != n
        or len(steps) != n
    ):
        raise ValueError("Unexpected public evaluation settings or trial count")
    times = []
    for i, (row, measured) in enumerate(zip(rows, steps)):
        status = row["status"]
        if (
            row["episode"] != i or measured["episode"] != i
            or status not in {"succeeded", "failed"}
            or (status == "succeeded") != measured["success"]
            or not 0 < measured["steps"] <= 3600
        ):
            raise ValueError(f"Invalid public outcome for trial {i}")
        if status == "succeeded":
            times.append(measured["steps"] / 60)
    return dict(
        n=n, successes=len(times), rate=len(times) / n,
        median_success_s=statistics.median(times) if times else None,
        log_sha256=sha(log),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("output", type=Path, help="New output directory")
    parser.add_argument("--envs", type=int, default=1, help="One trial per environment")
    parser.add_argument("--seed", type=int, default=9182)
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--zero-xy", action="store_true",
                        help="Diagnostic only: zero all five position features after extraction")
    args = parser.parse_args()
    model = args.checkpoint.resolve()
    if not model.is_file() or model.suffix != ".npz" or args.envs < 1:
        parser.error("Expected an existing .npz checkpoint and a positive environment count")
    out = args.output.resolve()
    source = ROLLOUT.read_text(encoding="utf-8")
    local = instrument(source, zero_xy=args.zero_xy)
    script = out / "local_rollout.py"
    compile(local, str(script), "exec")
    out.mkdir(parents=True, exist_ok=False)
    script.write_text(local, encoding="utf-8", newline="\n")
    diff = difflib.unified_diff(
        source.splitlines(True), local.splitlines(True), "scripts/rollout.py", script.name
    )
    (out / "rollout.diff").write_text("".join(diff), encoding="utf-8")
    meta = dict(
        official_cli=False, seed=args.seed, envs=args.envs, zero_xy=args.zero_xy,
        model_sha256=sha(model), eval_sha256=sha(TASK), rollout_sha256=sha(ROLLOUT),
        instrumented_sha256=sha(script),
        sources={p.name: sha(p) for p in sorted(HERE.glob("*.py"))},
    )
    (out / "launch.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    if args.prepare_only:
        print("Prepared local rollout. Simulation was not started.")
        return
    env = os.environ.copy()
    paths = [str(HERE), str(ROOT / "packages/simulator/src"), env.get("PYTHONPATH")]
    env["PYTHONPATH"] = os.pathsep.join(filter(None, paths))
    env.update(PYTHONUTF8="1", HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
               PRIVACY_CONSENT="N", OMP_NUM_THREADS="3", MKL_NUM_THREADS="3")
    cmd = [
        sys.executable, "-B", str(script), f"--task={TASK}",
        "--policy_type=local-visual-il", f"--policy_checkpoint_path={model}",
        "--device=cuda:0", "--enable_cameras", "--headless",
        f"--eval_rounds={args.envs}", f"--num_envs={args.envs}", f"--seed={args.seed}",
    ]
    if sys.platform == "win32":
        cmd.append("--kit_args=--/app/vulkan=false --d3d12 --/renderer/multiGpu/enabled=false")
    print(f"Running public scene with a custom policy. See {out / 'run.log'}", flush=True)
    with (out / "run.log").open("wb") as log:
        subprocess.run(cmd, env=env, cwd=out, stdout=log, stderr=subprocess.STDOUT, check=True)
    meta.update(summarize(out, args.seed, args.envs, meta["eval_sha256"]))
    (out / "result.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"{meta['successes']}/{meta['n']} successes, median simulated s: {meta['median_success_s']}")


if __name__ == "__main__":
    main()
