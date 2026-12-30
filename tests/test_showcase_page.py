"""Offline integrity tests for the published page, without image/video decoders."""
import base64
import csv
import hashlib
from html.parser import HTMLParser
from itertools import groupby
import json
from pathlib import Path
import re
import struct
import unittest

from scripts.showcase.results import load_results


ROOT = next(p for p in Path(__file__).resolve().parents if (p / "scripts/showcase/results.py").is_file())
SOURCE = ROOT / "scripts/showcase"
ENTRY = ROOT / "docs/entry-level/blockil"
MEDIA = ROOT / "docs/showcase/media"


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def decode(value):
    return base64.b64decode(value, validate=True)


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.blocks = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def handle_data(self, text):
        if self.lasttag in ("script", "style") and text.strip():
            self.blocks.append(text)


class TestShowcasePage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (MEDIA.parent / "explore.html").read_text(encoding="utf-8")
        page = Page()
        page.feed(cls.html)
        page.close()
        cls.tags = page.tags
        cls.css, cls.raw, cls.js = page.blocks
        cls.data = json.loads(cls.raw)

    def test_template_scripts_and_policy(self):
        self.assertEqual(self.css, (SOURCE / "style.css").read_text(encoding="utf-8").strip())
        self.assertEqual(self.js, (SOURCE / "interact.js").read_text(encoding="utf-8").strip())
        digest = base64.b64encode(hashlib.sha256(self.js.encode()).digest()).decode("ascii")
        layout = (SOURCE / "layout.html").read_text(encoding="utf-8")
        for key, value in (("STYLE", self.css), ("SCRIPT", self.js), ("CODEHASH", digest)):
            layout = layout.replace("%%" + key + "%%", value)
        self.assertEqual(self.html.replace(self.raw, "%%DATA%%"), layout)
        self.assertEqual([a for tag, a in self.tags if tag == "script"],
                         [{"id": "evidence", "type": "application/json"}, {}])
        ids = [a["id"] for _, a in self.tags if "id" in a]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertFalse(set(re.findall(r'\$\("([\w-]+)"\)', self.js)) - set(ids))
        policy, = [a["content"] for tag, a in self.tags if tag == "meta"
                   and a.get("http-equiv", "").lower() == "content-security-policy"]
        directives = {}
        for part in filter(str.strip, policy.split(";")):
            name, *values = part.split()
            self.assertNotIn(name, directives)
            directives[name] = set(values)
        self.assertEqual(directives["script-src"], {f"'sha256-{digest}'"})
        for name in ("default-src", "connect-src", "base-uri", "form-action"):
            self.assertEqual(directives[name], {"'none'"})
        for name, values in directives.items():
            if name != "script-src":
                self.assertFalse(values - {"'none'", "'unsafe-inline'", "blob:", "data:"}, name)

    def test_no_automatic_requests(self):
        for tag, attrs in self.tags:
            self.assertNotEqual(attrs.get("http-equiv", "").lower(), "refresh")
            for key in ("href", "src", "srcset", "poster", "data", "action", "ping"):
                if key == "href" and tag == "a":  # Reader-initiated links to the report are OK.
                    continue
                if key in attrs:
                    self.assertTrue(attrs[key].startswith(("#", "data:", "blob:")), attrs[key][:80])
        self.assertNotRegex(self.js, r"\b(fetch|XMLHttpRequest|EventSource|WebSocket|sendBeacon|import)\s*\(")
        self.assertNotRegex(self.css, r"(?i)@import")
        for value in re.findall(r"(?i)url\(([^)]*)\)", self.css):
            self.assertTrue(value.strip(" '\"").startswith(("data:", "#")))

    def test_evidence_and_timelines(self):
        for key, expected in load_results(ROOT).items():
            self.assertEqual(self.data[key], expected, key)
        pairs = sorted(rows(ENTRY / "paired12.csv"), key=lambda r: int(r["episode"]))
        self.assertEqual([int(r["episode"]) for r in pairs], list(range(12)))
        self.assertEqual(self.data["pairs"], [int(r["zero_max_inside"]) for r in pairs])
        self.assertEqual(self.data["time"], [[float(r["entry_simulation_s"]), float(r["advanced_simulation_s"])]
                                             for r in rows(MEDIA / "frames.csv")])
        self.assertEqual(len(self.data["ablation"]), 2)
        for value, name in zip(self.data["ablation"], ("with", "without")):
            self.assertTrue(decode(value) == (ENTRY / f"{name}-xy.jpg").read_bytes(), name)

    def test_transfer_frames(self):
        folder = MEDIA / "strips"
        index = json.loads((folder / "index.json").read_text(encoding="utf-8"))["cases"]
        cases = {r["case"]: r for r in self.data["new"]["G4"]}
        self.assertEqual(len(cases), 48)
        self.assertEqual(self.data["strips"].keys(), index.keys())
        self.assertEqual(index.keys(), cases.keys())
        for key, strip in self.data["strips"].items():
            meta = index[key]
            self.assertEqual(meta["end_step"], cases[key]["steps"])
            self.assertEqual(strip["steps"], meta["steps"])
            self.assertEqual(strip["capture"], meta["capture_steps"])
            self.assertEqual(strip["capture"], [s - s % 2 for s in strip["steps"]])
            self.assertEqual(meta["camera_frames"], [s // 2 + 1 for s in strip["steps"]])
            image = decode(strip["image"])
            self.assertEqual(hashlib.sha256(image).hexdigest(), meta["sha256"], key)
            self.assertTrue(image == (folder / f"{key}.webp").read_bytes(), key)

    def test_box_views(self):
        # The published JPEGs are transcoded. Full pixel checks belong to dashboard --check.
        views = self.data["boxViews"]
        self.assertEqual(views.keys(), {r["view"] for r in self.data["box"]})
        self.assertEqual(len(set(views.values())), 54)
        for name, value in views.items():
            self.assertTrue((ENTRY / "views" / name).read_bytes().startswith(b"\xff\xd8"), name)
            raw = decode(value)
            self.assertEqual(raw[:4] + raw[8:16], b"RIFFWEBPVP8 ", name)
            self.assertEqual(int.from_bytes(raw[4:8], "little") + 8, len(raw), name)
            self.assertEqual(struct.unpack_from("<HH", raw, 26), (1280, 480), name)

    def test_clips_and_posters(self):
        names = {"entry", "advanced"}
        self.assertEqual({a["id"] for tag, a in self.tags if tag == "video"}, names)
        self.assertEqual(self.data["posters"].keys(), names)
        self.assertEqual(self.data["clips"].keys(), names)
        self.assertEqual(len(set(self.data["clips"].values())), 2)
        meta = json.loads((MEDIA / "sources.json").read_text(encoding="utf-8"))
        durations = [int(row["duration_ms"]) for row in rows(MEDIA / "frames.csv")]
        self.assertEqual(len(durations), 251)
        for name in names:
            self.assertTrue(decode(self.data["posters"][name]) == (MEDIA / f"{name}-cover.png").read_bytes())
            source = (MEDIA / f"{name}.webp").read_bytes()
            self.assertEqual(hashlib.sha256(source).hexdigest(), meta["files"][f"{name}.webp"]["sha256"])
            # Single-track H.264, millisecond clock. Check sample count, frame durations and payload size.
            mp4 = decode(self.data["clips"][name])
            self.assertEqual(mp4[4:8], b"ftyp")
            self.assertLess(mp4.index(b"moov"), mp4.index(b"mdat"))
            self.assertEqual(struct.unpack_from(">HH", mp4, mp4.index(b"avc1", mp4.index(b"stsd")) + 28),
                             tuple(meta["size"]))
            self.assertEqual(struct.unpack_from(">II", mp4, mp4.index(b"mdhd") + 16), (1000, sum(durations)))
            self.assertEqual(struct.unpack_from(">I", mp4, mp4.index(b"stsz") + 12)[0], len(durations))
            offset = mp4.index(b"stts")
            count = struct.unpack_from(">I", mp4, offset + 8)[0]
            ticks = struct.iter_unpack(">II", mp4[offset + 12:offset + 12 + 8 * count])
            self.assertEqual(list(ticks), [(len(list(group)), dt) for dt, group in groupby(durations)])
            pos = mp4.index(b"mdat") - 4
            self.assertEqual(pos + struct.unpack_from(">I", mp4, pos)[0], len(mp4))


if __name__ == "__main__":
    unittest.main()
