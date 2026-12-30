"""Offline checks for the combined English report. No simulation or private files."""

from __future__ import annotations

import csv
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path("scripts/advanced/build_unified_report.py")
EVIDENCE = Path("docs/advanced-level/evidence")
DEPS = all(importlib.util.find_spec(p) for p in ("reportlab", "PIL", "pypdf"))

if DEPS:
    from pypdf import PdfReader

    spec = importlib.util.spec_from_file_location("report", ROOT / SCRIPT)
    rep = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rep)


def mutate(path, **fields):
    obj = rep.read(path)
    obj.update(fields)
    path.write_text(json.dumps(obj), encoding="utf8")


@unittest.skipUnless(DEPS, "Report tests require reportlab, Pillow and pypdf")
class TestReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # A clean tree prevents accidental reads from local worktrees, caches or outputs.
        work = tempfile.TemporaryDirectory()
        cls.addClassCleanup(work.cleanup)
        cls.root = Path(work.name) / "checkout"
        for pattern in (
            SCRIPT.as_posix(),
            "docs/report/assets/*",
            "docs/report/resources.json",
            "docs/entry-level/blockil/*.csv",
            "docs/entry-level/paired-audit/paired.csv",
            "docs/advanced-level/splits/heldout_cases.json",
            f"{EVIDENCE}/*.json",
            f"{EVIDENCE}/*.csv",
            f"{EVIDENCE}/e-*.png",
        ):
            for source in ROOT.glob(pattern):
                dst = cls.root / source.relative_to(ROOT)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, dst)
        cls.inputs = {f: rep.digest(f) for f in cls.root.rglob("*") if f.is_file()}

    @classmethod
    def tearDownClass(cls):
        if cls.inputs != {f: rep.digest(f) for f in cls.root.rglob("*") if f.is_file()}:
            raise AssertionError("The report builder changed an input file")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.out = self.tmp / "report.pdf"

    def build(self, *flags, people=None, ok=True):
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                str(SCRIPT),
                "--out",
                str(self.out),
                *map(str, flags),
            ],
            cwd=self.root,
            env={**os.environ, "CUDA_VISIBLE_DEVICES": "-1"},
            input=json.dumps({"members": people}) if people else "",
            capture_output=True,
            encoding="utf8",
        )
        self.assertEqual(result.returncode == 0, ok, result.stderr[-350:])
        if not ok:
            self.assertFalse(self.out.exists())
        return result

    def test_anonymous_report(self):
        self.build("--public")
        pdf = PdfReader(self.out)
        self.assertEqual(len(pdf.pages), 15)
        self.assertFalse(pdf.get_fields())
        text = "\n".join(p.extract_text() for p in pdf.pages)
        for term in (
            "17/18",
            "30 / 30",
            "50 / 50",
            "22,198",
            "Restricted",
            "Section 6.4",
            "private",
        ):
            self.assertIn(term, text)
        for name in (*rep.POLICY_NAMES.values(), *rep.CONTROL_NAMES.values(), "BlockIL, 10 demos"):
            self.assertIn(name, text)
        self.assertNotRegex(text, r"\b(?:[Vv][1-4]|G2|G4|[Vv]ersion [1-4])\b")
        self.assertNotIn("\x00", text)
        for term in ("\\Users\\", "/home/", "hf_", "@", "\ufffd", self.tmp.name):
            self.assertFalse(term in text or term in str(pdf.metadata))
        actual = {a.get_object()["/A"]["/URI"] for a in pdf.pages[-1]["/Annots"]}
        self.assertEqual(actual, set(rep.links(rep.REPORT / "resources.json").values()))
        self.assertEqual(len(actual), 9)

    def test_fresh_pairs_and_controlled_refits(self):
        self.build("--public", "--final")
        pdf = PdfReader(self.out)
        self.assertIn("546281", pdf.pages[7].extract_text())
        self.assertIn("23/30", pdf.pages[9].extract_text())
        self.assertIn("0.974/0.606", pdf.pages[8].extract_text())
        self.assertIn("0.989/0.615", pdf.pages[8].extract_text())
        for rel, before, after, msg in [
            ("docs/entry-level/paired-audit/paired.csv", "546281", "546282", "eight new paired starts"),
            ("docs/advanced-level/evidence/coverage-refit.csv", "omitted5", "rebuild7", "paired refit results"),
        ]:
            p = self.root / rel
            original = p.read_bytes()
            try:
                self.out.unlink(missing_ok=True)
                p.write_bytes(original.replace(before.encode(), after.encode(), 1))
                self.assertIn(msg, self.build("--public", "--final", ok=False).stderr)
            finally:
                p.write_bytes(original)

    def test_no_overwrite(self):
        self.out.write_bytes(b"original")
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), "--out", str(self.out)],
            cwd=self.root,
            capture_output=True,
            encoding="utf8",
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Choose a new PDF filename", result.stderr)
        self.assertEqual(self.out.read_bytes(), b"original")

    def test_training_and_selection_tables(self):
        folder = rep.REPORT / "assets"
        files = ("act-loss.csv", "blockil-errors.csv", "entry-rollouts.csv")
        for name in files:
            shutil.copyfile(folder / name, self.tmp / name)
        data = rep.read(folder / "measurements.json")
        rep.verify_scores(self.tmp, data)
        for name, field in zip(files, ("kl", "mae_deg", "scene_sha256")):
            with self.subTest(altered=field):
                records = rep.rows(folder / name)
                records[0][field] = "0"
                with (self.tmp / name).open("w", newline="", encoding="utf8") as stream:
                    writer = csv.DictWriter(stream, fieldnames=records[0])
                    writer.writeheader()
                    writer.writerows(records)
                with self.assertRaises(ValueError):
                    rep.verify_scores(self.tmp, data)
                shutil.copyfile(folder / name, self.tmp / name)

    def test_targeted_probe_requires_original_trajectory(self):
        for name in ("diag-pt22.json", "edge-physics-pt22.csv"):
            shutil.copyfile(rep.EV / name, self.tmp / name)
        summary = self.tmp / "diag-pt22.json"
        trials = rep.read(summary)["rows"]
        trials[-1]["trace_sha256"] = "0" * 64
        mutate(summary, rows=trials)
        with self.assertRaisesRegex(ValueError, "Mismatched G4 trajectory"):
            rep.pad_probe(self.tmp)

    def test_transfer_is_a_separate_pair(self):
        stem = "transfer55-a-g4-9324-9325"
        self.assertIsNone(rep.transfer_results(self.tmp))
        shutil.copyfile(rep.EV / "side-transfer-inputs.csv", self.tmp / "side-transfer-inputs.csv")
        csv_file = self.tmp / f"{stem}.csv"
        summary = self.tmp / f"{stem}-summary.json"
        csv_file.write_text("case,family_seed\n", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "Incomplete transfer"):
            rep.transfer_results(self.tmp)
        summary.write_text('{"transfer_check": false}', encoding="utf8")
        with self.assertRaisesRegex(ValueError, "Changed transfer"):
            rep.transfer_results(self.tmp)
        if (rep.EV / summary.name).is_file():
            rep.transfer_results(rep.EV)
            shutil.copyfile(rep.EV / csv_file.name, csv_file)
            for defect, message in (
                ({"seeds": [9318, 9321]}, "Changed transfer"),
                ({"prefix_mismatches": {"same_start": ["invalid"]}}, "Transfer start"),
                ({"candidate": {"pad_slide_cases": ["invalid"]}}, "Transfer pad"),
            ):
                with self.subTest(defect=message):
                    shutil.copyfile(rep.EV / summary.name, summary)
                    mutate(summary, **defect)
                    with self.assertRaisesRegex(ValueError, message):
                        rep.transfer_results(self.tmp)

    def test_final_requires_complete_audits(self):
        for flag in ("--heldout", "--cloud7", "--cloud55"):
            with self.subTest(missing=flag):
                r = self.build("--public", "--final", flag, self.tmp, ok=False)
                self.assertIn("Final report requires complete", r.stderr)

    def test_transfer_diagnostics_count_cases_once(self):
        cases = rep.rows(rep.EV / "transfer55-a-g4-9324-9325.csv")
        src = rep.EV / "transfer55-diagnostics.csv"
        self.assertAlmostEqual(rep.transfer_diagnostics(src, cases), 16.317779)
        self.assertEqual({r["case"] for r in rep.rows(src) if not int(r["stacked"])},
                         {r["case"] for r in cases if not int(r["control_stacked"])})
        tmp = self.tmp / src.name
        for field, value in (("trace_sha256", "f"*64), ("final_support_ticks", "29"), ("max_hit", "-14")):
            with self.subTest(field=field):
                entries = rep.rows(src)
                next(r for r in entries if r["stage"] == "terminal_geometry")[field] = value
                with tmp.open("w", encoding="utf8", newline="") as stream:
                    out = csv.DictWriter(stream, fieldnames=entries[0].keys())
                    out.writeheader()
                    out.writerows(entries)
                with self.assertRaises(ValueError):
                    rep.transfer_diagnostics(tmp, cases)

    def test_heldout_provenance_and_counts(self):
        summary = self.tmp / "heldout-v4-summary.json"
        cases = self.tmp / "heldout-v4-episodes.csv"
        shutil.copyfile(rep.EV / cases.name, cases)
        for field, value in (
            ("complete", False),
            ("verified", 29),
            ("invalid_cases", 1),
            ("succeeded", 31),
            ("missing_cases", 1),
            ("inspected_all_rgb", False),
            ("model_sha256", rep.PIN_SEVEN),
            ("verified_physical_end", 29),
            ("cases_sha256", "f" * 64),
        ):
            with self.subTest(field=field):
                shutil.copyfile(rep.EV / summary.name, summary)
                mutate(summary, **{field: value})
                with self.assertRaises(ValueError):
                    rep.upright_results(self.tmp, None)
        shutil.copyfile(rep.EV / summary.name, summary)
        with cases.open("ab") as fp:
            fp.write(b"\n")
        with self.assertRaises(ValueError):
            rep.upright_results(self.tmp, None)

    def test_reject_cross_model_summary(self):
        with (self.tmp / "advanced55-summary.json").open("w") as f:
            json.dump({"demos": 55, "model_sha256": rep.PIN_SEVEN}, f)
        with self.assertRaisesRegex(ValueError, "Mixed cloud versions"):
            rep.cloud_results(self.tmp, 55)

    def test_cloud_case_consistency(self):
        src = rep.EV / "advanced55-summary.json"
        if not src.is_file():
            self.skipTest("55-episode cloud evidence is pending")
        dst = self.tmp / "advanced55-cases.csv"
        shutil.copyfile(src, self.tmp / src.name)
        original = rep.rows(rep.EV / dst.name)
        for defect in ("missing", "duplicate", "mixed", "invalid", "pad", "speed",
                       "timing", "contact", "termination"):
            with self.subTest(defect=defect):
                trial = [r.copy() for r in original]
                row = next(r for r in trial if r["arm"] == "A")
                if defect == "missing":
                    trial.pop()
                elif defect == "duplicate":
                    trial[0] = trial[1]
                elif defect == "mixed":
                    row["model_sha256"] = rep.PIN_SEVEN
                elif defect == "invalid":
                    row["stacked"] = "7"
                elif defect == "pad":
                    row["pad_slide"] = "1"
                elif defect == "speed":
                    row = next(r for r in trial if int(r["stacked"]))
                    row["red_over_ticks"] = "1"
                elif defect == "timing":
                    row["steps"] = "1201"
                elif defect == "contact":
                    row["table_ticks"] = "0" if int(row["table_contact"]) else "1"
                elif defect == "termination":
                    row = next(r for r in trial if int(r["stacked"]))
                    row["termination"] = "stack_timeout"
                with dst.open("w", newline="", encoding="utf8") as f:
                    writer = csv.DictWriter(f, fieldnames=trial[0].keys())
                    writer.writeheader()
                    writer.writerows(trial)
                with self.assertRaises(ValueError):
                    rep.cloud_results(self.tmp, 55)

    def test_private_details_never_enter_team_pdf(self):
        people = [{"name": "Test A", "percent": 45}, {"name": "Test B", "percent": 55}]
        r = self.build("--public", "--details", "-", people=people, ok=False)
        self.assertNotIn("Test A", r.stderr + r.stdout)
        for a, b in ((41, 58), (-1, 101)):
            people[0]["percent"], people[1]["percent"] = a, b
            r = self.build("--school", "--details", "-", people=people, ok=False)
            self.assertIn("percentages must total 100", r.stderr)

    def test_command_pairs_require_trajectory_and_intervention(self):
        tested = []
        for count in (55, 7):
            name = f"advanced{count}"
            src = rep.EV / f"{name}-commands.csv"
            if not src.exists():
                continue
            trials = rep.rows(rep.EV / f"{name}-cases.csv")
            g2, g4 = ({r["case"]:r for r in trials if r["arm"] == k} for k in ("G2", "G4"))
            rep.command_check(src, count, g2, g4)
            tested.append(count)
            dst = self.tmp / src.name
            for key, value in (("first_command_delta", "99"), ("G4_trace_sha256", "0"*64),
                               ("G4_event", "invalid"), ("same_start", "0")):
                with self.subTest(model=count, field=key):
                    records = rep.rows(src)
                    next(r for r in records if r["case"] == "9322-58")[key] = value
                    with dst.open("w", newline="", encoding="utf8") as stream:
                        writer = csv.DictWriter(stream, fieldnames=records[0].keys())
                        writer.writeheader()
                        writer.writerows(records)
                    with self.assertRaises(ValueError):
                        rep.command_check(dst, count, g2, g4)
        if not tested:
            self.skipTest("Verified first-command comparisons are pending")

    def test_school_copy_uses_stdin_or_blank_form(self):
        people = [
            {"name": "Test A", "percent": 44.5},
            {"name": "Test B", "percent": 55.5},
        ]
        self.build("--school", "--details", "-", people=people)
        pdf = PdfReader(self.out)
        self.assertFalse(pdf.get_fields())
        page = pdf.pages[-1].extract_text()
        for item in ("Test A", "Test B", "44.5%", "55.5%"):
            self.assertIn(item, page)
        self.assertFalse(list(self.tmp.glob("*.json")))
        self.out = self.tmp / "blank.pdf"
        self.build("--school")
        pdf = PdfReader(self.out)
        self.assertEqual(len(pdf.get_fields()), 4)
        for a in pdf.pages[-1]["/Annots"]:
            field = a.get_object()
            if field["/Subtype"] == "/Widget":
                self.assertFalse(field["/V"])
                self.assertIsNotNone(field["/AP"]["/N"])

    def test_fillable_version_needs_audits_and_opt_in(self):
        for flags in (
            ("--public", "--final", "--fillable"),
            ("--school", "--fillable"),
            ("--school", "--final", "--fillable", "--details", "-"),
        ):
            with self.subTest(flags=flags):
                result = self.build(*flags, ok=False)
                self.assertIn("Use --fillable only", result.stderr)
        result = self.build("--school", "--final", "--fillable", "--cloud55", self.tmp, ok=False)
        self.assertIn("Final report requires complete", result.stderr)

    def test_unsafe_or_unpinned_links(self):
        p = self.tmp / "resources.json"
        for key, value in (
            ("public", ["repo"]),
            ("entry_model", "https://example.org/a/b"),
            ("repo", "https://github.com/a/b?query=test"),
            ("advanced7_data", "https://huggingface.co/datasets/a/b/tree/main"),
        ):
            with self.subTest(key=key):
                shutil.copyfile(rep.REPORT / p.name, p)
                mutate(p, **{key: value})
                with self.assertRaises(ValueError):
                    rep.links(p)

    def test_release_only_with_all_four_arms(self):
        runs = [rep.cloud_results(rep.EV, n) for n in (55, 7)]
        if not all(d and d["all_arms"]["complete"] and d["turn58"] for d in runs):
            self.skipTest("Complete paired cloud evidence is pending")
        self.build("--public", "--final")
        pdf = PdfReader(self.out)
        text = "\n".join(p.extract_text() for p in pdf.pages)
        self.assertEqual(text.count("TEAM COPY"), 15)
        self.assertNotIn("Pending", text)
        self.assertNotIn("REVIEW COPY", text)
        self.assertFalse(pdf.get_fields())
        self.assertIn("12.04°", text)
        self.assertIn("Six outcomes differed", " ".join(text.split()))
        self.assertIn("16.32 mm", " ".join(text.split()))
        self.assertIn("40/48", text)
        self.out = self.tmp / "form.pdf"
        self.build("--school", "--final", ok=False)
        self.build("--school", "--final", "--fillable")
        form = PdfReader(self.out)
        self.assertEqual(len(form.pages), 15)
        self.assertEqual(len(form.get_fields()), 4)
        self.assertTrue(all(not f.get("/V") for f in form.get_fields().values()))
        for page, official in zip(form.pages[:14], pdf.pages[:14], strict=True):
            self.assertEqual(page.extract_text().replace("SCHOOL FORM", "TEAM COPY"), official.extract_text())
        self.assertIn("before submitting", form.pages[-1].extract_text())


if __name__ == "__main__":
    unittest.main()
