"""Read the checked-in dashboard tables with the Python standard library only."""
import csv
import math
from collections import defaultdict
from pathlib import Path


ARMS = ("A", "B", "G2", "G4")
CHECKPOINTS = {
    "55": "db42e1aff668968ddee5a1b78780ea186867db9920cefd3dcc3ff388f6b1e1a1",
    "7": "8437a65b151e9adfd69d22da01d4994c4d0d5e87a1602eb85c7c054f07c528fc",
}
POSE = ("red_x_m", "red_y_m", "green_x_m", "green_y_m",
        "red_yaw_deg", "green_yaw_deg", "red_roll_deg")
OFFSETS = ((0, 0), (-3, 0), (3, 0), (0, -3), (0, 3), (-6, 0), (6, 0), (0, -6), (0, 6))


def _check(ok, message):
    if not ok:
        raise ValueError(message)


def _value(text):
    if text == "":
        return None
    try:
        return int(text)
    except ValueError:
        try:
            number = float(text)
        except ValueError:
            return text
        _check(math.isfinite(number), "Non-finite result")
        return number


def _read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            _check(None not in row and None not in row.values(), f"Malformed {path.name}")
            yield {k: _value(v) for k, v in row.items()}


def _boxes(path):
    rows = {}
    for r in _read(path):
        key = r["layout"], r["x_cm"], r["y_cm"]
        _check(key not in rows and type(r["first_step"]) is int and r["first_step"] > 0,
               f"Invalid or repeated box {key}")
        _check(all(isinstance(v, (float, int)) for k, v in r.items() if k not in ("view", "layout"))
               and all(r[k] in (0, 1) for k in ("last30_inside", "open_command", "stable"))
               and isinstance(r["view"], str) and r["view"].endswith(".jpg")
               and not set("/\\:") & set(r["view"]), f"Bad box data {key}")
        rows[key] = r
    order = [(layout, x, y) for layout in "ABCDEF" for x, y in OFFSETS]
    _check(set(rows) == set(order), "Expected six layouts and nine offsets")
    return [rows[k] for k in order]


def _episode(row, prefix="", arm="A"):
    case = row["case"]
    result = {k: row[k] for k in ("case", "family_seed")}
    for k in ("steps", "termination", "stacked", "placed", "speed_only", "righted_at_440", "executed", "table_ticks"):
        result[k] = row[prefix+k]
    n = result["steps"]
    _check(type(n) is int and 440 <= n <= 1200 and type(result["table_ticks"]) is int
           and 0 <= result["table_ticks"] <= n, f"Bad step counts {arm} {case}")
    if prefix:
        _check(row[prefix+"complete_launch"] == 1, f"Incomplete launch {case}")
        result["pad_slide"] = int(row.get(prefix+"early_lift_reason") == "pad_slide")
        result["table_contact"] = int(result["table_ticks"] > 0)
    else:
        result.update(pad_slide=row["pad_slide"], table_contact=row["table_contact"])
    end = result["termination"]
    before_grasp = ("plan_rejected", "no_visual_handoff", "followup_plan_rejected", "followup_planning_error")
    _check((end in before_grasp and n == 440) or (end == "stack_timeout" and n == 1200)
           or (end == "sustained_stack" and n > 440), f"Wrong termination {arm} {case}")
    _check(all(result[k] in (0, 1) for k in ("righted_at_440", "executed", "pad_slide", "table_contact"))
           and (not result["pad_slide"] or arm == "G4")
           and result["table_contact"] == (result["table_ticks"] > 0)
           and result["executed"] == (n > 440)
           and (result["stacked"], result["placed"], result["speed_only"]) in ((1, 1, 0), (0, 1, 1), (0, 0, 0))
           and result["stacked"] == (end == "sustained_stack"), f"Bad verdict {arm} {case}")
    return result


def _ordered(groups, seeds):
    cases = [f"{seed}-{i}" for seed in seeds for i in range(56, 80)]
    for arm, rows in groups.items():
        rows.sort(key=lambda r: r["case"])
        _check([r["case"] for r in rows] == cases, f"Missing, duplicate or unexpected case in {arm}")
    families = [r["family_seed"] for r in groups["A"]]
    _check(all(type(v) is int for v in families) and len(set(families))*2 == len(cases)
           and families[::2] == families[1::2]
           and all([r["family_seed"] for r in rows] == families for rows in groups.values()),
           "Mismatched case families")
    return families


def _transfer(evidence):
    inputs = {}
    for r in _read(evidence/"side-transfer-inputs.csv"):
        case = f"{r['pilot_seed']}-{r['index']}"
        _check(case not in inputs and all(isinstance(r[k], (float, int)) for k in POSE), "Invalid transfer pose")
        inputs[case] = r
    diagnostics = defaultdict(list)
    for r in _read(evidence/"transfer55-diagnostics.csv"):
        diagnostics[r["arm"], r["case"]].append(r)
    groups = {"A": [], "G4": []}
    for row in _read(evidence/"transfer55-a-g4-9324-9325.csv"):
        case = row["case"]
        pose = inputs.pop(case, None)
        _check(pose and pose["family_seed"] == row["family_seed"] and row["same_full_action"] in (0, 1),
               f"Wrong transfer pairing {case}")
        for arm, prefix in (("A", "control_"), ("G4", "candidate_")):
            item = _episode(row, prefix, arm)
            details = diagnostics.pop((arm, case), [])
            details.sort(key=lambda d: (d["stage"], d["metric"], d["link"] or ""))
            _check(len({(d["stage"], d["metric"], d["link"]) for d in details}) == len(details),
                   f"Duplicate diagnostic for {arm} {case}")
            for d in details:
                _check(d["trace_sha256"] == row[prefix+"trace_sha256"]
                       and all(d[k] == item[k] for k in ("stacked", "placed", "termination", "speed_only")),
                       f"Wrong diagnostic for {arm} {case}")
            needed = not item["stacked"] or row[prefix+"prefix_hazard_ticks"] or row[prefix+"v4_hazard_ticks"]
            _check(bool(details) == bool(needed), f"Missing or unexpected diagnostics for {arm} {case}")
            groups[arm].append(dict(item, same_full_action=row["same_full_action"], pose={k: pose[k] for k in POSE},
                                    diagnostics=[{k: v for k, v in d.items() if "sha" not in k} for d in details]))
    _check(not inputs and not diagnostics, "Unpaired transfer inputs or diagnostics")
    families = _ordered(groups, (9324, 9325))
    for a, b in zip(groups["A"][::2], groups["A"][1::2]):
        _check(a["pose"]["red_roll_deg"] == -90 and b["pose"] == dict(a["pose"], red_roll_deg=90),
               "Mismatched fall directions")
    return groups, families


def load_results(root: Path) -> dict:
    """Load Entry and Advanced cases, keeping the two checkpoints and new poses separate."""
    evidence = root/"docs/advanced-level/evidence"
    dev, families = {}, []
    for demos, model in CHECKPOINTS.items():
        groups = {arm: [] for arm in ARMS}
        for r in _read(evidence/f"advanced{demos}-cases.csv"):
            _check(r["arm"] in groups and r["model_sha256"] == model, "Wrong arm or checkpoint")
            groups[r["arm"]].append(_episode(r, arm=r["arm"]))
        current = _ordered(groups, (9318, 9321, 9322, 9323))
        _check(not families or families == current, "Development families differ by checkpoint")
        families = current
        dev[demos] = groups
    new, transferred = _transfer(evidence)
    _check(set(families).isdisjoint(transferred), "Transfer overlaps development")
    return {"box": _boxes(root/"docs/entry-level/blockil/box54.csv"), "dev": dev, "new": new}
