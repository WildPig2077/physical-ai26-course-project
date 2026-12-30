"""Verify the linked evidence without a network connection or the private raw archives."""
import csv
import hashlib
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MEDIA = ROOT / "docs/showcase/media"
EVIDENCE = ROOT / "docs/advanced-level/evidence"
ENTRY = ROOT / "docs/entry-level/blockil"


def rows(path):
    with path.open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ShowcaseMedia(unittest.TestCase):
    def test_recorded_clips(self):
        files = json.loads((MEDIA / "sources.json").read_text(encoding="utf-8"))
        self.assertFalse(files["frame_interpolation"])
        self.assertEqual(files["builder_sha256"], digest(ROOT / "scripts/showcase/build.py"))
        self.assertEqual(files["frame_map_sha256"], digest(MEDIA / "frames.csv"))
        for name, expected in files["files"].items():
            self.assertEqual(expected["sha256"], digest(MEDIA / name))
        frames = rows(MEDIA / "frames.csv")
        self.assertEqual(len(frames), 251)
        self.assertEqual(sum(int(r["duration_ms"]) for r in frames), 9333)
        self.assertEqual(int(frames[-1]["duration_ms"]), 1000)
        for i, frame in enumerate(frames):
            self.assertEqual(int(frame["index"]), i)
            self.assertEqual(int(frame["timestamp_ms"]), round(i * 1000 / 30))
            for name in ("entry", "advanced"):
                clip = files[name]
                expected = int(frame[name + "_source_frame"]) - clip["source_start_number"]
                self.assertAlmostEqual(
                    float(frame[name + "_simulation_s"]), expected / clip["source_fps"], places=5
                )
        self.assertEqual(files["entry"]["seed"], 9182)
        row = rows(EVIDENCE / "heldout-v4-episodes.csv")[0]
        self.assertEqual(row["case_id"], "held_in_dist_right_00")
        self.assertEqual(int(row["case_seed"]), 2048710330)
        self.assertEqual(int(row["episode"]), files["advanced"]["episode"])

    def test_diagnostic_images_are_linked_to_g4(self):
        mapping = rows(MEDIA / "transfer/mapping.csv")
        trials = {r["case"]: r for r in rows(EVIDENCE / "transfer55-a-g4-9324-9325.csv")}
        audited = [r for r in rows(EVIDENCE / "transfer55-diagnostics.csv") if r["arm"] == "G4"]
        self.assertEqual({r["case"] for r in audited}, {r["case"] for r in mapping})
        self.assertEqual(len(mapping), 14)
        self.assertEqual(len({r["filename"] for r in mapping}), len(mapping))
        self.assertEqual(sum(int(r["step"]) == 0 for r in mapping), 10)
        for r in mapping:
            original = trials[r["case"]]
            self.assertEqual(original["candidate_trace_sha256"], r["trace_sha256"])
            self.assertEqual(original["candidate_stacked"], r["stacked"])
            self.assertEqual(digest(MEDIA / "transfer" / r["filename"]), r["jpeg_sha256"])
            if r["step"] == "662":
                self.assertEqual(r["stacked"], "1")
                self.assertLess(int(r["last_contact_step"]), 662)

    def test_directions_pair_the_same_start_and_show_the_measured_result(self):
        page = (MEDIA.parent / "directions.md").read_text(encoding="utf-8")
        cases = {r["case"]: r for r in rows(EVIDENCE / "transfer55-a-g4-9324-9325.csv")}
        poses = {f"{r['pilot_seed']}-{r['index']}": r for r in rows(EVIDENCE / "side-transfer-inputs.csv")}
        frames = json.loads((MEDIA / "strips/index.json").read_text(encoding="utf-8"))["cases"]
        panels = re.findall(r"<details>(.*?)</details>", page, re.S)
        self.assertEqual(len(panels), 24)
        seen, scores = [], []
        for panel in panels:
            left, right = re.findall(r"\d{4}-\d{2}", panel.split("</summary>")[0])
            self.assertEqual(poses[left]["red_roll_deg"], "-90")
            self.assertEqual(poses[right]["red_roll_deg"], "90")
            self.assertEqual(poses[right], dict(poses[left], index=poses[right]["index"], red_roll_deg="90"))
            seen.extend((left, right))
            results = [int(cases[key]["candidate_stacked"]) for key in (left, right)]
            scores.append(tuple(results))
            self.assertEqual(re.findall(r"· (通過|未過)", panel), ["通過" if ok else "未過" for ok in results])
            self.assertEqual(re.findall(r"media/strips/([\d-]+)\.webp", panel), [left, left, right, right])
            for key in (left, right):
                entry = frames[key]
                self.assertEqual(entry["capture_steps"][5], 440)
                self.assertEqual(entry["end_step"], int(cases[key]["candidate_steps"]))
                self.assertIn(f"{key} 前視，{len(entry['steps'])} 格", panel)
                self.assertEqual(digest(MEDIA / f"strips/{key}.webp"), entry["sha256"])
            self.assertEqual(re.findall(r"第 ([\d,]+) 步結束", panel),
                             [f"{frames[k]['end_step']:,}" for k in (left, right)])
        self.assertCountEqual(seen, cases.keys())
        self.assertCountEqual(scores, [(1, 1)] * 17 + [(0, 1)] * 5 + [(1, 0), (0, 0)])

    def test_readme_box_grid_uses_the_measured_drift(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        grid = readme.split("### 收納盒位置實驗", 1)[1].split("<details>", 1)[0]
        linked = re.findall(r"\[(＜?[0-9.]+)\]\(docs/entry-level/blockil/views/([^)]+)\)", grid)
        data = rows(ENTRY / "box54.csv")
        self.assertEqual(len(data), 54)
        self.assertEqual(len(linked), len(data))
        for row, (label, filename) in zip(data, linked):
            self.assertEqual(filename, row["view"])
            drift = float(row["max_drift_mm"])
            if label == "＜0.01":
                self.assertLess(drift, 0.01)
            else:
                self.assertEqual(label, f"{drift:.2f}")
        self.assertTrue(all((ENTRY / "views" / name).is_file() for _, name in linked))
        self.assertEqual(grid.count("⚠"), 1 + sum(r["stable"] == "0" for r in data))


if __name__ == "__main__":
    unittest.main()
