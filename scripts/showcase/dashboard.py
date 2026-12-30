"""Build a self-contained, network-independent reader from the published evidence."""
from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import io
import json
from pathlib import Path
from statistics import median

from .clips import make_clips
from .results import load_results

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path(__file__).resolve().parent
DESTINATION = ROOT / "docs/showcase/explore.html"


def encoded(b):
    return base64.b64encode(b).decode("ascii")


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def checked(path, expected):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == expected, "Digest mismatch: " + path.name)
    return data


def pack_box_views(folder, rows):
    """Use the original 1280 x 480 camera pairs; only the compression changes."""
    from PIL import Image
    views = {}
    for row in rows:
        name = row["view"]
        with Image.open(folder / name) as frame:
            require(frame.size == (1280, 480) and frame.mode == "RGB", name)
            buf = io.BytesIO()
            frame.save(buf, "WEBP", quality=85, method=4)
            views[name] = encoded(buf.getvalue())
    require(len(views) == len(rows) == 54, "Repeated camera view")
    return views


def pack_strips(folder, rows):
    index = json.loads((folder / "index.json").read_text(encoding="utf-8"))
    require(set(index["cases"]) == {r["case"] for r in rows}, "Transfer cases do not match")
    require(index["columns"] == 3 and index["width"] * 3 == index["height"] * 4, "Strip layout")
    result = {}
    for r in rows:
        key = r["case"]
        meta = index["cases"][key]
        steps = meta["steps"]
        require(steps == sorted(set(steps)) and steps[0] == 0 and 440 in steps
                and steps[-1] <= r["steps"] and 6 <= len(steps) <= 9, key)
        require(meta["end_step"] == r["steps"] and meta["capture_steps"] == [step - step % 2 for step in steps]
                and meta["camera_frames"] == [step // 2 + 1 for step in steps], "Camera timing changed")
        data = checked(folder / (key + ".webp"), meta["sha256"])
        result[key] = {"steps": steps, "capture": meta["capture_steps"], "image": encoded(data)}
    return result


def build_payload(root):
    docs = root / "docs"
    entry = docs / "entry-level/blockil"
    adv = docs / "advanced-level/evidence"
    media = docs / "showcase/media"
    payload = load_results(root)
    box = payload["box"]
    public = read(entry / "public50.csv")
    held = read(adv / "heldout-v4-episodes.csv")
    require(len(public) == 50 and all(r["success"] == "1" and r["steps"] == "1522" for r in public),
            "Recheck the public-scene headline")
    require(len(held) == 30 and all(r["succeeded"] == "True" and r["verified_physical_end"] == "True" for r in held)
            and median(float(r["completion_time_s"]) for r in held) == 12.3, "Recheck upright outcomes")
    pairs = sorted(read(entry / "paired12.csv"), key=lambda r: int(r["episode"]))
    require([int(r["episode"]) for r in pairs] == list(range(12))
            and all(r["seed"] == "443" and r["v1"] == "succeeded" for r in pairs)
            and sum(r["zero_xy"] == "succeeded" for r in pairs) == 3, "Recheck the visual ablation")
    payload["pairs"] = [int(r["zero_max_inside"]) for r in pairs]
    require(all((num == 3) == (r["zero_xy"] == "succeeded") for num, r in zip(payload["pairs"], pairs)),
            "Inconsistent box counts")
    shifts = [r[k + "_open_shift_mm"] for r in box if abs(r["x_cm"]) + abs(r["y_cm"]) == 6
              for k in ["blue", "green", "red"]]
    require(len(shifts) == 72 and round(median(shifts), 3) == .229 and sum(r["stable"] for r in box) == 52,
            "Recheck box shifts and stability")
    for count, expected in (("55", [86, 87, 90, 90]), ("7", [85, 82, 88, 88])):
        groups = payload["dev"][count]
        require([sum(r["stacked"] for r in groups[a]) for a in ("A", "B", "G2", "G4")] == expected,
                "Recheck the four paired controllers")
    a, g4 = payload["new"]["A"], payload["new"]["G4"]
    require([i["stacked"] for i in a] == [i["stacked"] for i in g4]
            and sum(i["stacked"] for i in a) == 40 and not any(i["pad_slide"] for i in g4)
            and sum(i["same_full_action"] for i in a) == 43, "Transfer narrative needs review")
    source = json.loads((media / "sources.json").read_text(encoding="utf-8"))
    for name, record in source["files"].items():
        checked(media / name, record["sha256"])
    payload["time"] = [[float(r["entry_simulation_s"]), float(r["advanced_simulation_s"])]
                       for r in read(media / "frames.csv")]
    require(len(payload["time"]) == 251, "Wrong camera timeline")
    payload["boxViews"] = pack_box_views(entry / "views", box)
    payload["strips"] = pack_strips(media / "strips", g4)
    payload["ablation"] = [encoded((entry / f"{name}-xy.jpg").read_bytes()) for name in ("with", "without")]
    payload["posters"] = {k: encoded((media / f"{k}-cover.png").read_bytes()) for k in ("entry", "advanced")}
    payload["clips"] = {k: encoded(v) for k, v in make_clips(root).items()}
    return payload


def build(root=ROOT):
    template = (SOURCE / "layout.html").read_text(encoding="utf-8")
    js = (SOURCE / "interact.js").read_text(encoding="utf-8").strip()
    css = (SOURCE / "style.css").read_text(encoding="utf-8").strip()
    data = json.dumps(build_payload(root), ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    for tag, value in [("STYLE", css), ("CODEHASH", encoded(hashlib.sha256(js.encode()).digest())),
                       ("SCRIPT", js), ("DATA", data.replace("<", "\\u003c"))]:
        key = "%%" + tag + "%%"
        require(template.count(key) == 1, key)
        template = template.replace(key, value)
    return template.encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=DESTINATION, type=Path)
    parser.add_argument("--check", action="store_true", help="Compare to a fresh in-memory build")
    args = parser.parse_args()
    html = build()
    if args.check:
        require(args.out.read_bytes() == html, "Dashboard differs from the current evidence or codec versions")
    else:
        if args.out.suffix.lower() != ".html":
            parser.error("--out must end in .html")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes(html)
    print(args.out.name, len(html), "bytes", hashlib.sha256(html).hexdigest())


if __name__ == "__main__":
    main()
