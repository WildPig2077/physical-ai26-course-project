"""Dashboard data contract. Use only the published CSVs and Python's standard library."""
import csv
import json
from pathlib import Path
import tempfile
import unittest

from scripts.showcase.results import load_results


ROOT = next(p for p in Path(__file__).resolve().parents if (p/"docs/entry-level/blockil/box54.csv").is_file())
EVIDENCE = Path("docs/advanced-level/evidence")
BOX = Path("docs/entry-level/blockil/box54.csv")


class TestShowcaseResults(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_results(ROOT)

    def test_box_layouts_and_numeric_values(self):
        rows = self.data["box"]
        self.assertEqual([r["layout"] for r in rows], [k for k in "ABCDEF" for _ in range(9)])
        self.assertEqual(len(set(r["view"] for r in rows)), 54)
        self.assertEqual(sum(r["stable"] for r in rows), 52)
        self.assertEqual(sum(r["last30_inside"] for r in rows), 54)
        self.assertEqual(rows[0]["max_drift_mm"], 6.434734)
        for row in rows:
            for key, value in row.items():
                self.assertIsInstance(value, str if key in ("layout", "view") else (int, float))

    def test_checkpoints_and_arms_remain_separate(self):
        for pin, strict, placed in (("55", [86,87,90,90], [90,92,95,96]), ("7", [85,82,88,88], [92,92,95,96])):
            groups = self.data["dev"][pin]
            self.assertEqual(list(groups), ["A","B","G2","G4"])
            for arm, expected, supported in zip(groups, strict, placed):
                rows = groups[arm]
                self.assertEqual([r["case"] for r in rows],
                                 [f"{s}-{i}" for s in (9318,9321,9322,9323) for i in range(56,80)])
                self.assertEqual(sum(r["stacked"] for r in rows), expected)
                self.assertEqual(sum(r["placed"] for r in rows), supported)
                self.assertEqual(sum(r["table_contact"] for r in rows), int(pin == "55" and arm == "B"))
                self.assertEqual(sum(r["pad_slide"] for r in rows), int(pin == "55" and arm == "G4"))

    def test_transfer_poses_and_diagnostics_are_bound_to_the_right_arm(self):
        for arm in ("A", "G4"):
            rows = self.data["new"][arm]
            self.assertEqual(len(rows), 48)
            self.assertEqual(sum(r["same_full_action"] for r in rows), 43)
            self.assertEqual(sum(r["stacked"] for r in rows), 40)
            self.assertEqual(sum(len(r["diagnostics"]) for r in rows), 13)
            a,b = rows[:2]
            self.assertEqual(a["pose"]["red_roll_deg"], -90)
            self.assertEqual(b["pose"], dict(a["pose"], red_roll_deg=90))
            self.assertEqual(a["pose"]["green_x_m"], 3.325978)
            reason = a["diagnostics"][0]
            self.assertEqual((reason["arm"], reason["final_support_ticks"], a["placed"]), (arm,30,0))
            self.assertIsNone(reason["link"])
            hit = rows[9]["diagnostics"][0]
            self.assertEqual((hit["case"], hit["link"], hit["max_hit"]), ("9324-65","panda_rightfinger",0.587299))
        text = json.dumps(self.data, allow_nan=False)
        self.assertNotRegex(text, r"sha256|https?://|base64|[a-f0-9]{64}")

    def test_inputs_reordered_missing_mixed_or_nonfinite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tables = {}

            def write(name, rows):
                path = root/(BOX if name == BOX.name else EVIDENCE/name)
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("w", encoding="utf-8", newline="") as f:
                    out = csv.DictWriter(f, fieldnames=tables[name][0])
                    out.writeheader()
                    out.writerows(rows)

            for name in ("box54.csv", "advanced55-cases.csv", "advanced7-cases.csv", "side-transfer-inputs.csv",
                         "transfer55-a-g4-9324-9325.csv", "transfer55-diagnostics.csv"):
                with (ROOT/(BOX if name == BOX.name else EVIDENCE/name)).open(encoding="utf-8-sig", newline="") as f:
                    tables[name] = list(csv.DictReader(f))
                write(name, reversed(tables[name]))
            self.assertEqual(load_results(root), self.data)

            for name, change in (
                ("box54.csv", None),
                ("advanced55-cases.csv", dict(model_sha256="9"*64)),
                ("advanced7-cases.csv", dict(family_seed="123")),
                ("advanced7-cases.csv", dict(case="9318-57")),
                ("advanced7-cases.csv", dict(termination="stack_timeout")),
                ("side-transfer-inputs.csv", dict(red_roll_deg="90")),
                ("side-transfer-inputs.csv", dict(red_x_m="NaN")),
                ("transfer55-a-g4-9324-9325.csv", dict(candidate_complete_launch="0")),
                ("transfer55-diagnostics.csv", dict(trace_sha256="f"*64)),
                ("transfer55-diagnostics.csv", None),
            ):
                with self.subTest(name=name, change=change):
                    rows = tables[name]
                    write(name, rows[1:] if change is None else [dict(rows[0], **change), *rows[1:]])
                    with self.assertRaises(ValueError):
                        load_results(root)
                    write(name, rows)
