"""Build two front-camera previews with a common playback period from archived trials.

Needs CPython 3.11, Pillow 11.3 (with libwebp 1.5), PyAV 15.1 and NumPy 1.26.
No video interpolation or camera motion is introduced. Existing files are protected.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

import av
import numpy as np
import PIL
from PIL import Image, ImageSequence, features

ENTRY_SHA = "563397f23d42d100def1434ac4d904d0dd1155063cf2ad66d1a8a3d7998d8cd7"
HOUSE_SHA = "1a7ed135a71ac3e92eee3a31f3780a23f5843fff58ee0e1aaf8be233c602c3da"
TRACE_SHA = "9603cdf1f046dc10fd22e87d9cde363068e4b5ce5e3bd049f1dd8adc1cd89cb5"
MODEL_SHA = "db42e1aff668968ddee5a1b78780ea186867db9920cefd3dcc3ff388f6b1e1a1"
WIDTH, HEIGHT, FPS, MOVES = 448, 336, 30, 250
PTS = [round(i * 1000 / FPS) for i in range(MOVES + 1)]
DELAYS = [b - a for a, b in zip(PTS, PTS[1:])] + [1000]
CAMERA = {
    "entry": dict(x=140, y=24, first=21, last=1521, rate_hz=60, start_number=0, cover=153, speed=3.0),
    "advanced": dict(x=80, y=24, first=20, last=370, rate_hz=30, start_number=1, cover=142, speed=1.4),
}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def crop(name):
    x, y = CAMERA[name]["x"], CAMERA[name]["y"]
    return x, y, x + WIDTH, y + HEIGHT


def indices(name):
    cfg = CAMERA[name]
    return [cfg["first"] + round(i * (cfg["last"] - cfg["first"]) / MOVES) for i in range(MOVES + 1)]


def entry(folder):
    source = folder / "dual-camera.mp4"
    info = read(folder / "video-check.json")
    check(sha(source) == info["video_sha256"] == ENTRY_SHA, "Entry source video changed.")
    check(info["seed"] == 9182 and info["episode"] == 0 and info["order"] == ["front", "wrist"]
          and info["fps"] == 60 and info["frames"] == info["success_step"] == 1522
          and info["original_success"] == "succeeded", "Entry timing or episode mismatch.")
    keep = set(indices("entry"))
    out = []
    with av.open(str(source)) as f:
        stream = f.streams.video[0]
        check(stream.average_rate == 60 and (stream.width, stream.height) == (1280, 480), "Entry video format.")
        for n, frame in enumerate(f.decode(video=0)):
            check(frame.time_base * frame.pts * 60 == n, "Entry clock is not contiguous.")
            if n in keep:
                out.append(frame.to_image().crop(crop("entry")))
    check(n + 1 == 1522, "Entry video is incomplete.")
    return out


def advanced(folder):
    source = folder / "ep000_rgb.npz"
    trace = folder / "ep000.npz"
    info = read(folder / "summary.json")
    ep = info["episodes"][0]
    check(sha(source) == HOUSE_SHA and sha(trace) == ep["trace_sha256"] == TRACE_SHA, "Held-out archives changed.")
    check(info["model_sha256"] == MODEL_SHA and info["seed"] == 20261229 and info["split_count"] == 30
          and len(info["episodes"]) == 30 and ep["episode"] == 0 and ep["case_seed"] == 2048710330,
          "Held-out archive does not match the selected model, split or case.")
    check(ep["case_id"] == "held_in_dist_right_00" and ep["steps"] == 738 and ep["succeeded"] is True
          and ep["verified_physical_end"] is True and ep["unique_frames"]["front"] == 370
          and info["camera_period_s"]["front"] == 1 / 30, "Held-out timing or episode mismatch.")
    with np.load(trace, allow_pickle=False) as t:
        check(t["camera_order"].tolist() == ["front", "wrist"] and
              np.array_equal(t["camera_frames"][:, 0], np.arange(739) // 2 + 1), "Advanced frame indices differ.")
    out, stream = [], hashlib.sha256()
    keep = set(indices("advanced"))
    with np.load(source, allow_pickle=False) as frames:
        for n in range(1, 371):
            rgb = frames[f"front_{n:04d}"]
            check(rgb.dtype == np.uint8 and rgb.shape == (480, 640, 3), "Invalid camera frame.")
            stream.update(rgb)
            if n in keep:
                out.append(Image.fromarray(rgb).crop(crop("advanced")))
    check(stream.hexdigest() == ep["rgb_stream_sha256"]["front"], "Advanced front pixel stream differs.")
    return out


def write_loop(path, frames, quality):
    with path.open("xb") as f:
        frames[0].save(f, format="WEBP", save_all=True, append_images=frames[1:], duration=DELAYS, loop=0,
                       quality=quality, method=4, minimize_size=False)


def validate(path, originals):
    errors = []
    with Image.open(path) as anim:
        check(anim.format == "WEBP" and anim.info.get("loop") == 0 and anim.n_frames == MOVES + 1,
              "Loop length or repeat setting changed.")
        check(not set(anim.info) & {"icc_profile", "exif", "xmp"}, "Unexpected metadata.")
        for i, frame in enumerate(ImageSequence.Iterator(anim)):
            frame.load()
            check(frame.size == (WIDTH, HEIGHT) and frame.info["timestamp"] == PTS[i]
                  and frame.info["duration"] == DELAYS[i], f"Unexpected frame timing or dimensions at {i}.")
            decoded = frame.convert("RGB")
            errors.append(np.abs(np.asarray(decoded, np.int16) - np.asarray(originals[i], np.int16)).mean())
    check(max(errors) < 3.0 and sum(DELAYS) == 9333, "Decoded result differs from the source sequence.")
    return float(max(errors))


def build(entry_dir, heldout_dir, out):
    out.mkdir(parents=True, exist_ok=True)
    files = ["sources.json", "frames.csv"]
    for arm in CAMERA:
        files.extend([arm + ".webp", arm + "-cover.png"])
    if any((out / f).exists() for f in files):
        raise FileExistsError("Use an output directory without earlier results.")
    summary = dict(size=[WIDTH, HEIGHT], duration_ms=sum(DELAYS), motion_ms=PTS[-1], still_ms=DELAYS[-1],
                   nominal_fps=FPS, frames_per_loop=MOVES + 1, loop="infinite", quality=88, frame_interpolation=False,
                   versions=dict(pillow=PIL.__version__, libwebp=features.version("webp"), pyav=av.__version__,
                                 numpy=np.__version__), input_sha256={"dual-camera.mp4": ENTRY_SHA,
                                 "ep000_rgb.npz": HOUSE_SHA, "ep000.npz": TRACE_SHA},
                   builder_sha256=hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
                   files={})
    ledger = [dict(index=i, timestamp_ms=PTS[i], duration_ms=DELAYS[i]) for i in range(len(DELAYS))]
    for name, reader, folder in [("entry", entry, entry_dir), ("advanced", advanced, heldout_dir)]:
        settings = CAMERA[name]
        frames = reader(folder)
        check(len(frames) == MOVES + 1, "Missing source frames.")
        webp, cover = out / (name + ".webp"), out / (name + "-cover.png")
        write_loop(webp, frames, summary["quality"])
        error = validate(webp, frames)
        with cover.open("xb") as f:
            frames[settings["cover"]].save(f, format="PNG", compress_level=9)
        with Image.open(cover) as poster:
            check(poster.tobytes() == frames[settings["cover"]].tobytes(), "Cover differs from source.")
        for i, (src, frame) in enumerate(zip(indices(name), frames, strict=True)):
            ledger[i][name + "_source_frame"] = src
            ledger[i][name + "_simulation_s"] = f'{(src - settings["start_number"]) / settings["rate_hz"]:.6f}'
            ledger[i][name + "_crop_rgb24_sha256"] = hashlib.sha256(frame.tobytes()).hexdigest()
        summary[name] = dict(source_frame_first=settings["first"], source_frame_last=settings["last"],
                             source_fps=settings["rate_hz"], speed_multiplier=settings["speed"],
                             source_start_number=settings["start_number"], crop_left_top_right_bottom=crop(name),
                             source_cover_frame=indices(name)[settings["cover"]], max_frame_rgb_mae=error)
        for file in (webp, cover):
            summary["files"][file.name] = {"bytes": file.stat().st_size, "sha256": sha(file)}
        del frames
    summary["entry"].update(seed=9182, episode=0)
    summary["advanced"].update(batch_seed=20261229, case_seed=2048710330, case_id="held_in_dist_right_00",
                               episode=0, model_sha256=MODEL_SHA)
    summary["loop_bytes"] = sum((out / (n + ".webp")).stat().st_size for n in CAMERA)
    check(summary["loop_bytes"] < 3000000, "The two animations exceed the target size.")
    with (out / "frames.csv").open("x", encoding="ascii", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(ledger[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(ledger)
    summary["frame_map_sha256"] = sha(out / "frames.csv")
    with (out / "sources.json").open("x", encoding="utf-8", newline="\n") as f:
        print(json.dumps(summary, indent=2, allow_nan=False), file=f)
    print(summary["files"], summary["loop_bytes"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--entry", type=Path, required=True, help="BlockIL evidence folder with the demo and video-check.json")
    cli.add_argument("--heldout", type=Path, required=True, help="Independent 30-episode archive including episode 0")
    cli.add_argument("--out", type=Path, required=True, help="Output directory for two animations, two covers, frames.csv and sources.json")
    args = cli.parse_args()
    build(args.entry, args.heldout, args.out)
