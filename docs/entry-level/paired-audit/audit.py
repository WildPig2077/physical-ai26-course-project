"""Audit matched starts from two unmodified BlockIL launcher outputs (Python 3.11)."""
import argparse
import csv
import hashlib
import json
import math
import statistics
import sys
from pathlib import Path

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/blockil"))
import run_public

SEED, SIZE = 546281, 8
MODELS = (
    "312dd386ec6e43e71d45d89ddb18da03bd0bd9f41a20a6b54dadc0c0e1d80a8b",
    "fdc70602261a7035ce1da4c8fe5d9381ce3a44316ff6e9528352c2a0521623f8",
)
CENTERS = {"green": (3.45, .82), "blue": (3.33, .82), "red": (3.39, .72)}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load(folder, expected_model):
    meta = json.loads((folder / "result.json").read_text())
    require(meta["model_sha256"] == expected_model and meta["zero_xy"] is False,
            "Check model hash or ablation flag.")
    require(meta["seed"] == SEED and meta["envs"] == SIZE, "Wrong seed or batch size.")
    require(meta["rollout_sha256"] == run_public.sha(run_public.ROLLOUT), "Rollout source changed.")
    require(meta["eval_sha256"] == run_public.sha(run_public.TASK), "Task changed.")
    check = run_public.summarize(folder, SEED, SIZE, meta["eval_sha256"])
    require(all(meta[k] == v for k, v in check.items()), "Launcher result mismatch.")
    log, = (folder / "outputs/rollout").glob("*.jsonl")
    header, *trials = run_public.read_rows(log)
    header.pop("checkpoint")
    header.pop("eval_file")
    return meta, header, trials, run_public.read_rows(folder / "steps.jsonl")


def csv_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def training_starts(folder):
    """First recorded XY of each colored block, keyed by actual episode index."""
    episodes = {}
    columns = ["object_position." + color + "_block" for color in CENTERS]
    for file in sorted((folder / "data").glob("*/*.parquet")):
        data = pq.read_table(file, columns=["episode_index", "frame_index", *columns])
        for idx, frame in enumerate(data["frame_index"].to_pylist()):
            if frame == 0:
                ep = data["episode_index"][idx].as_py()
                require(ep not in episodes, "Duplicate first row.")
                episodes[ep] = [data[col][idx].as_py()[:2] for col in columns]
    require(set(episodes) == set(range(24)), "Expected all 24 IK demonstrations.")
    return list(episodes.values())


def compare(first, second, teacher):
    m, h, t, s = load(first, MODELS[0])
    n, g, u, w = load(second, MODELS[1])
    require(g == h, "Different simulator setup.")
    require(m["instrumented_sha256"] == n["instrumented_sha256"], "Different launcher.")
    # The launcher was refactored between batches. Compare the generated executable
    # and the imported source files; run_public.py itself is not loaded at inference.
    require(run_public.sha(first / "local_rollout.py") == m["instrumented_sha256"]
            == run_public.sha(second / "local_rollout.py"), "Executed script mismatch.")
    for key in ("visual_adapter.py", "policy.py", "observe.py"):
        require(m["sources"][key] == n["sources"][key], "Different adapters.")
    prior = csv_rows(ROOT / "docs/report/assets/entry-rollouts.csv")
    seen = {row["scene_sha256"] for row in prior}
    require(SEED not in {int(row["seed"]) for row in prior}, "Seed in earlier comparison.")
    coverage = csv_rows(ROOT / "docs/entry-level/blockil/coverage.csv")
    cells = {(x["dataset"], x["block"], int(x["x_index"]), int(x["y_index"])):
             int(x["starts"]) >= int(x["required"]) for x in coverage if x["grid"] == "teacher"}
    starts = training_starts(teacher)
    rows = []
    for a, b, c, d in zip(t, u, s, w, strict=True):
        require(a["factors"] == b["factors"] and a["instruction"] == b["instruction"],
                f"Unmatched start at episode {a['episode']}")
        scene = json.dumps([a["factors"], a["instruction"]], sort_keys=True).encode("utf8")
        digest = hashlib.sha256(scene).hexdigest()
        require(digest not in seen, "Duplicated scene in current or earlier evaluations.")
        seen.add(digest)
        row = dict(seed=SEED, episode=a["episode"], scene_sha256=digest)
        positions = a["factors"]["object_position"]
        row["instruction"] = a["instruction"]
        row["lighting"] = json.dumps(a["factors"]["lighting"], sort_keys=True)
        for color, (cx, cy) in CENTERS.items():
            x, y, z = positions[color + "_block"]
            require(abs(x-cx) <= .03001 and abs(y-cy) <= .03001, "Outside public start range.")
            row.update({f"{color}_{axis}_m": v for axis, v in zip("xyz", (x, y, z))})
        for count, version, step in ((10, "v1", c), (24, "v2", d)):
            row[f"covered_{count}"] = int(all(
                cells[version, color, int(row[f"{color}_x_m"] >= cx), int(row[f"{color}_y_m"] >= cy)]
                for color, (cx, cy) in CENTERS.items()
            ))
            row[f"success_{count}"] = int(step["success"])
            row[f"steps_{count}"] = step["steps"]
        row["nearest_training_mm"] = min(
            max(math.dist(positions[color + "_block"][:2], p) for color, p in zip(CENTERS, sample))
            for sample in starts
        ) * 1000
        rows.append(row)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ten", type=Path)
    parser.add_argument("twentyfour", type=Path)
    parser.add_argument("teacher24", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rows = compare(args.ten, args.twentyfour, args.teacher24)
    with args.output.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    for count in (10, 24):
        success = [r[f"steps_{count}"] for r in rows if r[f"success_{count}"]]
        print(count, "demos:", len(success), "/", len(rows), "median simulated seconds:",
              statistics.median(success) / 60 if success else None,
              "covered:", sum(r[f"covered_{count}"] for r in rows))
    print("Outcome changes:", sum(r["success_10"] != r["success_24"] for r in rows))


if __name__ == "__main__":
    main()

