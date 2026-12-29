"""Offline tip-assist screen, never a simulation or an estimate of intervention success.

Use --check FILE for a plain standard-library recount. With data available, use
--root ARCHIVES --out FILE to verify the pinned runs and re-evaluate the fixed
observer and intervention logic. The output file must be new.
"""
import argparse
from collections import Counter
import csv
import hashlib
from pathlib import Path

# Each SHA-256 pins an original summary.json, including the protocol hash,
# order and every trace / image hash. Repeats have their own entries.
RUNS = {
    "db18": (24, "a0baf2a04d4c8467d0536fd2319681c1d53fa24875894e2d3f5523a426eab8e9"),
    "dr18": (24, "25913b00008ef0d5f259692a0dafe3173536269d1054ce037d811c82eca95368"),
    "df18": (24, "d21f9b5b92106e31a814839d837d96a58478befbd3ecb1898cd089c9891c195d"),
    "b21": (24, "0dbef956d5fd03da603804d03b961566b00a6e666b0059cb431cc5d7e04a2cd7"),
    "r21": (24, "54d5c0a3e2ed57cdf27e329530bda466315e60daa6fbd811ccd6f270505dea53"),
    "o21": (24, "a18ae87cf5af3cb80c1b5cbd0d7165ac9e14c21c5b4f3497255b5200b25c3c1f"),
    "f21": (24, "f912570d21756d91859832a7610c7b13058c2722a0fd20fcba4905ef19fd43b0"),
    "d2": (9, "1c8be957c25dbf76cc9657dbc202cba1bad6e416524bb9fb0f9d8696763401b9"),
    "db22": (24, "739fbd7d7fb09ca9fe0806124fd63b5e0c07e97c7c7baac01c4377daa4b8bb3b"),
    "dr22": (24, "c9fc9b4188e3a62d5f6c9b52faa50c091fcaa07f3b25e31fc49e18a8a0c5f6b4"),
    "df22": (24, "74b2c0bdffd690897f7eb6052a614b16f4a0f479d83c2858dea7a639294b8b61"),
    "db23": (24, "da9d98e8f5f7ba8e29c7c7113d9ccd14ad3477e5998eed74ee354c25a93a8e28"),
    "df23": (24, "01b60992686abe59e3751f5739ccd63a5e9406efe95c2d0e1bfa9a56b3027d40"),
    "fr8": (8, "a989490c5425dcff39db7fcbafa1d0c3356c5225c6452efda04abd7386aadff1"),
    "fup": (8, "2ffcf076c91bcc546c01f7ff74901d1f2ac4880fc826988505fea85636d8f4e1"),
    "or8": (8, "d5591e76dbadb77f565432d5a1d3f4e9b76de07dce272b471a0792a8b0191490"),
    "ra8": (8, "2de5ef79e355910d6fb04cce59ffb6fdd2d217e567b4b06e29e785f1912cf014"),
    "rb8": (8, "fe6d2dd87390c4788a6b481bfcf9ba69a023dda6a739952faa54cdb7e7fd5a67"),
    "dfup": (8, "cee70f986d00c2c7593b38013b5d48a309b57c1ad8094d936bd214a5758f0931"),
    "dbup": (8, "6b858634bd0091d8c25442b211c1424ab98d2dcdbe5d74666ebcba65898e9399"),
    "b21repeat": (24, "94be34b01784878e7277470235a95be3f6f752aeea4dd652fc82cb95d7848b28"),
    "f21repeat": (24, "6837584c37e26a9e22d68d0bdd48deefe698977ba2f9faf441f7341f71af02cc"),
}
EXCLUDED = {"plan_rejected", "gate_blocked", "reposition"}
EVALUABLE = {"out_of_reach", "large_deficit", "over_balance", "small_deficit"}
CSV_SHA256 = "7a0b2c7d137b3ecb68a359ff41ff4fe91fa7cd8817051e10495394762a10a9c7"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def route(row):
    if row.get("reposition"):
        return "reposition"
    if not row["plan"]["ok"]:
        return "plan_rejected"
    if not row["push_started"]:
        return "gate_blocked"
    return None


def replay(folder, row, scene, trace):
    import numpy as np
    from PIL import Image
    from scripts.diagnostics.house_righting import audit, tip_assist
    gate = row["gate"]["step"]
    begin = gate + 72
    old = trace["nominal_arm"][begin:begin+174]
    check(old.shape == (174, 7) and 174 <= gate <= 192 and row["gate"]["passed"], "gate")
    camera = {k: scene["cameras"]["front"][k] for k in ("pos_m", "quat_wxyz", "intrinsics")}

    def frame(step):
        key = f"step{step:04d}-front"
        with Image.open(folder / (key + ".png")) as im:
            im = np.asarray(im.convert("RGB"))
        check(audit.sha(im) == row["frame_sha256"][key], "changed RGB")
        return im

    first = audit.estimate(frame(0), camera)
    for k in ("red_xy", "red_yaw_deg", "roll_deg", "green_xy", "green_yaw_deg"):
        audit.same(first[k], row["input"][k], "changed initial estimate", 1e-6)
    updated, event = tip_assist.choose(old, 270-begin, trace["joint_pos"][270],
                                       row["plan"], row["input"], frame(270), camera)
    changed = begin + 1 + np.flatnonzero((old != updated).any(axis=1))
    check(np.array_equal(changed, np.arange(271, 318) if event["applied"] else []),
          "out-of-window targets")
    return event


def generate(root):
    import numpy as np
    from scripts.diagnostics.house_righting import audit, tip_assist

    for mod, expected in [(tip_assist, "a308e7ce33e74525d7999f22d412f8bf4e7ad6378256b0037c94f54a7a64161e"),
                          (tip_assist.roof_observer, "e4c6b53e5d8c55bfdc611b599f5f2b39f685351d91c24f6e49d202dd706e6b11")]:
        raw = Path(mod.__file__).read_bytes().replace(b"\r\n", b"\n")
        check(hashlib.sha256(raw).hexdigest() == expected, "changed screen code")

    for batch, (n, expected) in RUNS.items():
        path = root / batch
        check(digest(path / "summary.json") == expected, "different batch " + batch)
        summary = audit.load(path / "summary.json")
        trial = audit.load(path / "trial.json")
        check(digest(path / "trial.json") == summary["protocol_sha256"]
              and trial["kind"] == summary["kind"] == "vision"
              and trial["seed"] == summary["seed"]
              and len(summary["episodes"]) == n
              and trial["indices"] == [r["index"] for r in summary["episodes"]], "batch protocol")
        for row in summary["episodes"]:
            folder = path / f"ep{row['index']:03d}"
            check(audit.load(folder / "summary.json") == row and
                  digest(folder / "reset.json") == row["reset_sha256"] and
                  digest(folder / "trace.npz") == row["trace_sha256"], "changed episode")
            scene = audit.load(folder / "reset.json")
            with np.load(folder / "trace.npz", allow_pickle=False) as fp:
                trace = dict(fp)
            reason = route(row)
            info = dict(reason=reason, applied=False) if reason else replay(folder, row, scene, trace)
            obs = info.get("observation", {})
            # Physical outcome is an annotation from the historical run only.
            audit.check_samples(trace, row, scene)
            audit.righted(row, trace)
            yield dict(batch=batch, seed=trial["seed"], case=row["index"], reason=info["reason"],
                       applied=int(info["applied"]), estimate_deg=obs.get("turn_deg"),
                       low_deg=obs.get("low_deg"), high_deg=obs.get("high_deg"),
                       need_mm=round(info["need_mm"], 5) if "need_mm" in info else None,
                       original_righted=int(row["righting"]["passed"]), original_strict=int(row["stacked"]),
                       rgb270_sha256=row["frame_sha256"]["step0270-front"], trace_sha256=row["trace_sha256"])


def recount(rows):
    check(Counter(r["batch"] for r in rows) == {b: n for b, (n, _) in RUNS.items()}, "batch sizes")
    check(len({(r["batch"], r["case"]) for r in rows}) == len(rows), "duplicate row")
    counts = Counter()
    for r in rows:
        reason = r["reason"]
        check(reason in EXCLUDED | EVALUABLE | {"uncertain"}, "unknown reason")
        check(int(r["applied"]) == int(reason == "small_deficit"), "inconsistent intervention")
        check(bool(r["estimate_deg"]) == (reason not in EXCLUDED), "missing historical observation")
        for key in ("original_righted", "original_strict"):
            check(int(r[key]) in (0, 1), "bad outcome")
        counts[reason] += 1
    print("records", len(rows), "distinct placements", len({(r["seed"], r["case"]) for r in rows}),
          "trace hashes", len({r["trace_sha256"] for r in rows}))
    print("triggered", [(r["batch"], r["case"]) for r in rows if int(r["applied"])])
    for reason, n in sorted(counts.items()):
        group = [r for r in rows if r["reason"] == reason]
        print(reason, n, "original righted", sum(int(r["original_righted"]) for r in group),
              "original strict", sum(int(r["original_strict"]) for r in group))
    print("not applicable", sum(counts[r] for r in EXCLUDED), "uncertain", counts["uncertain"],
          "classifiable", sum(counts[r] for r in EVALUABLE))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--root", type=Path)
    mode.add_argument("--check", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if bool(args.root) != bool(args.out):
        parser.error("Use --out only and always with --root")
    if args.root:
        from importlib.util import find_spec
        if not find_spec("scripts.diagnostics.house_righting.tip_assist"):
            parser.error("Run --root from the isolated tip-assist.patch build using python -m scripts.analysis.house_tip_screen")
        rows = list(generate(args.root))
        with args.out.open("x", encoding="utf-8", newline="") as fp:
            writer = csv.DictWriter(fp, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    source = args.out or args.check
    check(hashlib.sha256(source.read_bytes().replace(b"\r\n", b"\n")).hexdigest() == CSV_SHA256,
          "screen output differs from the pinned CSV")
    with source.open(encoding="utf-8", newline="") as fp:
        recount(list(csv.DictReader(fp)))


if __name__ == "__main__":
    main()
