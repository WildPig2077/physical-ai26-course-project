"""Render the four synchronized Isaac Sim camera views of the T019 green-block pilot."""

import argparse
import json
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw, ImageFont


WIDTH, HEIGHT = 1344, 1176
FRAME_RATE = 60
GREEN = "green_block"
PHASE_NAMES = {
    "approach": "開爪對準",
    "grasp_and_carry": "夾持與搬運",
    "release_and_settle": "放手後觀察",
}


def read_run(path):
    metadata = json.loads((path / "metadata.json").read_text(encoding="utf-8"))
    summary = json.loads((path / "summary.json").read_text(encoding="utf-8"))
    rows = [json.loads(line) for line in (path / "steps.jsonl").read_text(encoding="utf-8").splitlines()]
    if len(rows) != summary["steps"] or len(rows) < 2:
        raise ValueError(f"Incomplete replay in {path}")
    return metadata, summary, rows


def camera_files(path, row):
    images = row["images"]
    if set(images) != {"front", "wrist"}:
        raise ValueError(f"{path} needs both camera images at step {row['step']}. Replay with --image-every 1.")
    return [path / images[camera]["path"] for camera in ("front", "wrist")]


def render(a_path, b_path, comparison_path, output, font_path):
    a_meta, a_summary, a_rows = read_run(a_path)
    b_meta, b_summary, b_rows = read_run(b_path)
    for field in ("commands_sha256", "initial", "step_dt_s"):
        if a_meta[field] != b_meta[field]:
            raise ValueError(f"Paired replays disagree on {field}")
    if abs(a_meta["step_dt_s"] - 1 / FRAME_RATE) > 1e-9:
        raise ValueError("The video timeline expects 60 Hz physics.")
    comparison = json.loads(comparison_path.read_text(encoding="utf-8"))
    divergence = comparison[GREEN].get("first_position_difference_over_1_mm")
    events = {}
    for field, label in (
        ("first_bilateral_contact_step", "首次雙指接觸"),
        ("first_box_membership_step", "綠塊根節點首次入盒"),
    ):
        a_step, b_step = a_summary[field][GREEN], b_summary[field][GREEN]
        if a_step is not None and a_step == b_step:
            events[a_step] = label
    if divergence:
        events[divergence["step"]] = f"放手後位置差 {divergence['distance_mm']:.3f} mm"
    box_contacts = [
        next((row["step"] for row in rows if "storage_box" in row["contacts"][GREEN]), None)
        for rows in (a_rows, b_rows)
    ]
    if None not in box_contacts and box_contacts[0] == box_contacts[1]:
        events[box_contacts[0]] = "綠塊首次接觸盒子"

    regular = ImageFont.truetype(str(font_path), 24)
    small = ImageFont.truetype(str(font_path), 20)
    large = ImageFont.truetype(str(font_path), 36)
    accents = ("#78cee9", "#9ae4ac")
    total = len(a_rows)
    ordered_events = sorted(events.items())
    camera_hz = {
        round(FRAME_RATE * (rows[-1]["images"][camera]["camera_frame"] - rows[0]["images"][camera]["camera_frame"])
              / (total - 1))
        for rows in (a_rows, b_rows) for camera in ("front", "wrist")
    }
    if len(camera_hz) != 1:
        raise ValueError("Camera update rates disagree between views or replays")
    camera_hz = camera_hz.pop()
    output.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = subprocess.Popen([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-n", "-f", "rawvideo",
        "-pix_fmt", "rgb24", "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FRAME_RATE), "-i", "-",
        "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "19", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(output),
    ], stdin=subprocess.PIPE)
    try:
        for step, (a, b) in enumerate(zip(a_rows, b_rows, strict=True), 1):
            if (
                a["step"] != step or b["step"] != step or a["action"] != b["action"]
                or a["phase"] != b["phase"]
            ):
                raise ValueError(f"Unmatched replay step {step}")
            slow = any(event - 6 <= step <= event + 6 for event in events)
            canvas = Image.new("RGB", (WIDTH, HEIGHT), "#0d141b")
            draw = ImageDraw.Draw(canvas)
            draw.text((20, 10), "T019｜單顆綠色橋形積木", font=large, fill="#f1f5f9")
            draw.text((22, 59), f"Isaac Sim 5.1.0 · 共用初態與八維命令 · 物理 {FRAME_RATE} Hz · 相機 {camera_hz} Hz",
                      font=small, fill="#b7cbd7")
            time_label = f"{step:03d} / {total} 步   {step / FRAME_RATE:.2f} 秒   {'1/4 倍速' if slow else '原速'}"
            draw.text((1324, 20), time_label, font=regular, fill="#f1f5f9", anchor="ra")
            for x, label, pair, color in (
                (16, "原版", camera_files(a_path, a), accents[0]),
                (688, "BridgeCompound", camera_files(b_path, b), accents[1]),
            ):
                draw.text((x, 90), label, font=regular, fill=color)
                for y, camera, image in zip((124, 616), ("前視", "腕部"), pair, strict=True):
                    with Image.open(image) as raw:
                        if raw.size != (640, 480):
                            raise ValueError(f"Unexpected camera size {raw.size} in {image}")
                        canvas.paste(raw, (x, y))
                    draw.rounded_rectangle((x + 10, y + 10, x + 76, y + 43), radius=5, fill="#101922")
                    draw.text((x + 20, y + 13), camera, font=small, fill="#f1f5f9")
            phase = PHASE_NAMES[a["phase"]]
            recent = [label for event, label in ordered_events if 0 <= step - event <= 16]
            if recent:
                phase = f"{phase}｜{recent[-1]}"
            if step == total and all(summary["inside_at_last_step"][GREEN] for summary in (a_summary, b_summary)):
                phase = f"{phase}｜兩版綠塊在末步均位於盒內"
            draw.text((17, 1100), phase, font=regular, fill="#f1f5f9")
            draw.rounded_rectangle((18, 1150, 1326, 1157), radius=3, fill="#324554")
            draw.line((18, 1154, 18 + 1308 * step / total, 1154), fill=accents[1], width=7)
            for index, (event, label) in enumerate(ordered_events):
                color = "#ffc880" if step >= event else "#9db2be"
                draw.text((18 + index * 326, 1129), f"{event:03d}  {label}", font=small, fill=color)
                x = 18 + 1308 * event / total
                draw.line((x, 1149, x, 1166), fill="#ffc880", width=2)
            repetitions = 4 if slow else 1
            if step == 1 or step == total:
                repetitions += FRAME_RATE
            frame = canvas.tobytes()
            for _ in range(repetitions):
                ffmpeg.stdin.write(frame)
    finally:
        ffmpeg.stdin.close()
        code = ffmpeg.wait()
    if code:
        raise RuntimeError(f"ffmpeg failed with exit code {code}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("compound", type=Path)
    parser.add_argument("comparison", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--font", type=Path, required=True, help="A Traditional Chinese-capable TTF/TTC")
    args = parser.parse_args()
    render(args.original, args.compound, args.comparison, args.output, args.font)


if __name__ == "__main__":
    main()
