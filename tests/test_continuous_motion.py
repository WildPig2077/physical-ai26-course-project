"""Offline checks for the Issue #4 diagnostic. Isaac Sim is not imported."""

import sys
import unittest
from pathlib import Path
import numpy as np

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "scripts/diagnostics/continuous_motion"),
)
try:
    from signals import OPEN, CLOSE, physical_trials, scenario, suites
    from measure import compare_steps, score
finally:
    sys.path.pop(0)


class TestMotion(unittest.TestCase):
    def setUp(self):
        self.a = np.arange(297 * 8, dtype=np.float32).reshape(-1, 8) / 1000
        self.a[:, 7] = 1
        self.a[CLOSE:OPEN, 7] = -1

    def test_single_trace_and_per_joint(self):
        with self.assertRaises(ValueError):
            scenario("J1_1", np.tile(self.a[:, None], (1, 9, 1)))
        for lane in suites("errors"):
            for label in lane:
                diff = scenario(label, self.a) - self.a
                self.assertFalse(diff[:, 7].any())
                if label.startswith("J"):
                    joint, deg = label.split("_")
                    expected = np.zeros_like(diff)
                    expected[:, int(joint[1:]) - 1] = np.radians(float(deg))
                    np.testing.assert_allclose(diff, expected, atol=2e-7)

    def test_timing(self):
        a = self.a
        np.testing.assert_array_equal(scenario("lag_6", a)[6:], a[:-6])
        arm = scenario("arm_3", a)
        np.testing.assert_array_equal(arm[3:, :7], a[:-3, :7])
        np.testing.assert_array_equal(arm[:, 7], a[:, 7])
        for n in (-12, 1, 6, 12):
            jaw = scenario(f"jaw_{n}", a)
            np.testing.assert_array_equal(jaw[:, :7], a[:, :7])
            np.testing.assert_array_equal(
                np.flatnonzero(jaw[:, 7] < 0), np.arange(CLOSE + n, OPEN + n)
            )
        for n in (2, 3, 4):
            np.testing.assert_array_equal(
                scenario(f"rate_{n}", a), a[np.arange(len(a)) // n * n]
            )

    def test_design(self):
        self.assertEqual(len(set(physical_trials())), 54)
        self.assertEqual(
            [sum(map(len, suites(s))) * 9 for s in ("baseline", "timing", "errors")],
            [27, 225, 1080],
        )

    def test_comparison_uses_measured_arm_not_finger_or_command(self):
        for case, n in (("flow", 297), ("stop", 450)):
            with self.subTest(case=case):
                t = (np.arange(n) - CLOSE) / 60
                cmd = np.ones((n, 8))
                cmd[CLOSE : n - 99, 7] = -1
                a = dict(t=t, q=np.zeros((n, 9)), cmd=cmd[:, :7])
                b = dict(t=t, q=a["q"].copy(), cmd=cmd)
                b["q"][62, 4] = -0.0006249696
                b["q"][0, 7] = 0.02
                row = compare_steps(a, b, case)
                self.assertEqual(row["max_abs_q_rad"], 0.0006249696)
                self.assertEqual((row["peak_step"], row["peak_joint"]), (62, "J5"))
                self.assertEqual(row["matching_arm_steps"], n)
                self.assertEqual(row["original_jaw"], "schedule")
                self.assertEqual(compare_steps(b, b, case)["original_jaw"], "recorded")

    def test_comparison_rejects_changed_time_commands_and_incomplete_state(self):
        a = dict(t=(np.arange(297) - CLOSE) / 60, q=np.zeros((297, 9)), cmd=self.a)
        b = dict(a, cmd=self.a.copy())
        b["cmd"][33, 5] += 1e-4
        with self.assertRaisesRegex(ValueError, "step 33, J6"):
            compare_steps(a, b, "flow")
        b = dict(a, cmd=self.a.copy())
        b["cmd"][CLOSE, 7] = 1
        with self.assertRaisesRegex(ValueError, "gripper"):
            compare_steps(a, b, "flow")
        for bad in (
            dict(t=a["t"] + 1 / 60),
            dict(q=a["q"][:-1]),
            dict(cmd=self.a[:, :7]),
        ):
            with self.subTest(field=next(iter(bad))), self.assertRaises(ValueError):
                compare_steps(a, {**a, **bad}, "flow")

    def test_missing_grip_and_excess_contact(self):
        hand = np.tile([0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0], (297, 1))
        obj = np.tile(hand[:, None, :], (1, 4, 1))
        obj[:, 0, 2] = 0.04
        obj[CLOSE + 30 : OPEN, 0, 2] += 0.1
        hand[CLOSE + 30 : OPEN, 2] = 0.1
        force = np.zeros((297, 11, 4, 3))
        d = dict(hand=hand, obj=obj, pf=force, cmd=self.a)
        self.assertFalse(score(d, 0)["passed"])
        force[CLOSE + 1 : CLOSE + 6, 9:, 0, 2] = 0.2
        self.assertFalse(score(d, 0)["first6"])
        force[CLOSE + 1 : OPEN, 9:, 0, 2] = 0.2
        self.assertTrue(score(d, 0)["passed"])
        force[OPEN, 10, 3, 1] = 0.2
        self.assertFalse(score(d, 0)["passed"])
