"""CPU-only contracts for the independent E preplanning diagnostics."""
import unittest

import numpy as np

from scripts.diagnostics.house_righting import side_plan as plan

up = plan.up
Q0 = np.r_[0., np.deg2rad(-34), 0., -3*np.pi/4, 0., np.pi/2, np.pi/4, .04, .04]


def fixture(x, y, diff=45.):
    red = np.array([3.34, .88])
    green = red + np.array([x, y]) @ up._axes(62.)[:2, :2]
    return dict(red_xy=red, red_yaw_deg=62., roll_deg=-90,
                green_xy=green, green_yaw_deg=62.-diff)


class CandidateChecks(unittest.TestCase):
    def test_original_unchanged(self):
        for case, mm in ((fixture(.15, .02), 3), (fixture(0., -.08), 3),
                         (fixture(0., -.125), 0), (fixture(0., -.125), 2),
                         (fixture(0., -.125), 4)):
            before, m = plan.raised_push.path(Q0, **case, raise_mm=mm)
            after, n = plan.path(Q0, **case, raise_mm=mm)
            self.assertEqual(m, n)
            for key in before:
                np.testing.assert_array_equal(before[key], after[key])

    def test_tool_only(self):
        case = fixture(0., -.125)
        _, before = plan.raised_push.path(Q0, **case, raise_mm=3)
        self.assertEqual(before["violations"], ["tool_bridge"])
        refs, m = plan.path(Q0, **case)
        self.assertTrue(m["ok"])
        self.assertGreaterEqual(m["tool_bridge_mm"], 5.)
        self.assertGreaterEqual(m["tool_table_mm"], 24.)
        self.assertGreaterEqual(m["prepush_roof_mm"], 5.)
        self.assertEqual(m["roof_bridge_mm"], before["roof_bridge_mm"])
        self.assertEqual([len(refs[k]) for k in ("approach", "push", "exit", "cancel")],
                         [174, 72, 174, 174])
        q = np.column_stack((refs["approach"][-4:], np.full((4, 2), .04)))
        measured = plan.geometry(q, m)
        np.testing.assert_allclose(measured[:, 5], up.geometry(q, before)[:, 5], atol=1e-8)
        self.assertTrue(up.gate(measured))
        for key, value in ((0, 26.999), (2, 2.001), (3, -2.001), (5, 2.501)):
            wrong = measured.copy()
            wrong[-1, key] = value
            self.assertFalse(up.gate(wrong))
        end = plan.geometry(np.r_[refs["push"][-1], .04, .04], m)[0]
        self.assertAlmostEqual(end[0], 32., places=2)
