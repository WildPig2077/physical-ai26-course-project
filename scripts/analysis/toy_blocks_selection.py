"""T041 development-only comparison of two frozen policies, candidate first."""

import argparse
import json
import math
from pathlib import Path
from statistics import median

from scripts.analysis.toy_blocks_metrics import INTEGRAL, OBJECTS, TIME, evaluate

BATCH = 30
RATE = 60


def _batch(candidate, baseline, cases, layouts):
    """Delegate pairing, timeout, reset and missing-signal handling to T039."""
    result = evaluate(candidate, baseline)
    pairs = result["paired"]
    if pairs["P"] != BATCH or any(result[key]["R"] != BATCH for key in ("a", "b")):
        raise ValueError("Need 30 valid S/F pairs; inspect T039 unpaired and aborted attempts")
    for side in (candidate, baseline):
        if any(row["step_dt_s"] != 1 / RATE for row in side["attempts"]):
            raise ValueError("Selection requires 60 Hz inputs")
    for row in candidate["attempts"]:
        case = row["case_id"]
        layout = tuple(tuple(row["reset"][obj][:2]) for obj in OBJECTS)
        if case in cases or layout in layouts:
            raise ValueError("Repeated case_id or initial block and box XY layout")
        cases.add(case)
        layouts.add(layout)

    def scores(side):
        return {row["case_id"]: row[INTEGRAL] for row in result[side]["attempts"]}

    new, old = scores("a"), scores("b")
    common = [p for p in pairs["pairs"] if p["outcome"] == "SS"]
    # Positive values always favor the candidate. Use steps to avoid rounding at 0.5 s.
    times = [None if p[TIME] is None else round(-RATE * p[TIME]) for p in common]
    jerk = []
    for pair in common:
        case = pair["case_id"]
        x, y = new[case], old[case]
        jerk.append(math.log(y) - math.log(x) if x and y and x > 0 and y > 0 else None)
    return {k: pairs[k] for k in ("SS", "SF", "FS", "FF")}, times, jerk


def _compare(groups, threshold):
    values = groups[0] + groups[1]
    if None in values:
        return "missing", None
    center = median(values)
    centers = [median(group) for group in groups]
    direction = 1 if center > 0 else -1
    count = sum(direction * x > 0 for x in values)
    summary = dict(median=center, batch_medians=centers, supporting=count, n=len(values))
    if all(abs(x) < threshold - 1e-12 for x in [center, *centers]):
        return "close", summary
    if (
        abs(center) >= threshold - 1e-12
        and all(direction * x > 0 for x in centers)
        and 5 * count >= 3 * len(values)
    ):
        return ("candidate" if direction > 0 else "baseline"), summary
    return "unresolved", summary


def select(first, second=None):
    """Pass one or two (candidate, baseline) pairs of T039 input dictionaries."""
    cases, layouts = set(), set()
    a, time_a, jerk_a = _batch(*first, cases, layouts)
    report = {"batches": [a]}

    def finish(stage, decision):
        return {**report, "stage": stage, "decision": decision}

    d = a["SF"] - a["FS"]
    k = a["SF"] + a["FS"]
    if abs(d) >= 5 and d * d >= 4 * k:
        if second is not None:
            raise ValueError("Early stop in batch 1; do not pool an additional batch")
        return finish("P1", "candidate" if d > 0 else "baseline")
    if second is None:
        return finish("P1", "extend")

    b, time_b, jerk_b = _batch(*second, cases, layouts)
    report["batches"].append(b)
    e = b["SF"] - b["FS"]
    k += b["SF"] + b["FS"]
    lead = d + e
    if abs(lead) >= 4 and 4 * lead**2 >= 9 * k and d * e >= 0:
        return finish("P1", "candidate" if lead > 0 else "baseline")
    if lead != 0 or abs(d) > 1 or k > 12:
        return finish("P1", "unresolved")
    if min(a["SS"], b["SS"]) < 15:
        return finish("P2", "too_few_SS")

    decision, report["saved_steps"] = _compare([time_a, time_b], RATE / 2)
    if decision != "close":
        return finish("P2", decision)
    decision, report["log_baseline_over_candidate"] = _compare([jerk_a, jerk_b], -math.log(0.9))
    return finish("P3", "unresolved" if decision == "close" else decision)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", nargs=2, type=Path, action="append", required=True,
                        metavar=("CANDIDATE", "BASELINE"))
    args = parser.parse_args()
    if len(args.batch) > 2:
        parser.error("At most two batches")
    try:
        batches = [[json.loads(p.read_text(encoding="utf-8-sig")) for p in paths] for paths in args.batch]
        print(json.dumps(select(*batches), allow_nan=False, indent=2))
    except (OSError, ValueError, TypeError, KeyError, OverflowError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
