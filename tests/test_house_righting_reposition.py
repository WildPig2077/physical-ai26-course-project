"""CPU tests with synthetic poses and arm-only observations, no saved episodes."""
import unittest

import numpy as np

from scripts.diagnostics.house_righting import audit_reposition, controller, side_plan
from scripts.diagnostics.house_righting import side_reposition as stage


class RepositionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.q = np.r_[0., np.deg2rad(-34), 0., -3*np.pi/4, 0., np.pi/2, np.pi/4, .04, .04]
        red = np.array([3.34, .88])
        green = red + np.array([-.028, -.086]) @ stage.up._axes(62.)[:2, :2]
        params = dict(red_xy=red, red_yaw_deg=62., roll_deg=-90, green_xy=green, green_yaw_deg=40.)
        _, cls.rejected = side_plan.path(cls.q, **params)
        cls.pose = dict(params, ok=True, reason="side")
        cls.prepared = stage.prepare(cls.q, cls.pose, cls.rejected)
        cls.first, cls.slide = cls.prepared
        cls.hover = cls.first["exit"][-1]
        cls.d = np.asarray(cls.slide["push_dir_xy"])
        cls.new = dict(cls.pose, red_xy=red+.046*cls.d)
        cls.second, cls.plan = stage.second(cls.q, cls.new, cls.slide, cls.hover)

    def test_dispatch(self):
        self.assertTrue(stage.eligible(self.pose, self.rejected))
        self.assertFalse(stage.eligible(dict(self.pose, ok=False), self.rejected))
        self.assertFalse(stage.eligible(dict(self.pose, reason="setpoint"), self.rejected))
        for bad in ([], ["tool_bridge"], ["roof_bridge", "table"], ["ik_rejected"]):
            self.assertIsNone(stage.prepare(self.q, self.pose, dict(self.rejected, violations=bad)))

    def test_sweeps(self):
        audit_reposition.sweeps(self.pose, self.slide, True, .050)
        audit_reposition.sweeps(self.new, self.plan, False, .050)
        self.assertGreaterEqual(self.slide["cancel_roof_mm"], 5.)
        self.assertGreaterEqual(self.plan["connector"]["cancel_roof_mm"], 5.)
        with self.assertRaises(ValueError):
            audit_reposition.sweeps(self.new, dict(self.plan, roof_bridge_mm=4.), False, .050)
        with self.assertRaises(ValueError):
            stage.second(self.q, dict(self.new, red_xy=self.pose["red_xy"]+.004*self.d),
                         self.slide, self.hover)

    def simulate(self, *, veto=0, lost=False, alarm=0):
        cmds, frames = [], []
        # Gate holds are controlled with the measured aperture, never a label.
        def observe(i):
            q = self.q.copy()
            if 171 <= i <= 192:
                q[:7] = self.first["approach"][-1]
            if 319 <= i <= 340:
                q[:7] = self.second["approach"][-1]
            if (veto == 1 and 171 <= i <= 192) or (veto == 2 and 319 <= i <= 340):
                q[7:] = .03
            forces = np.zeros((11, 17))
            if i == alarm and alarm:
                forces[9, 1] = 1.
            return q, np.zeros(9), forces, np.zeros(4)

        def look():
            frames.append(len(cmds))
            return dict(self.new, ok=False) if lost else self.new

        record, refs, heights = stage.run(self.q, self.pose, self.rejected, self.prepared,
                                         controller.Controller(self.q), observe, cmds.append, look)
        self.assertEqual(refs.shape, (440, 7))
        self.assertEqual(heights.shape, (441, 6))
        self.assertEqual(len(cmds), 440)
        self.assertTrue(np.all(abs(np.diff(np.array(cmds)[:, :7], axis=0))*60 <= stage.p.LIMIT))
        return record, refs, frames

    def test_recheck(self):
        row, _, frames = self.simulate()
        self.assertEqual(frames, [252])
        self.assertEqual(row["reposition"]["gate"]["step"], 174)
        self.assertEqual(row["gate"]["step"], 322)
        self.assertTrue(row["push_started"])

    def test_first_cancel(self):
        row, refs, frames = self.simulate(veto=1)
        self.assertEqual(frames, [])
        self.assertEqual(row["reposition"]["gate"]["step"], 192)
        self.assertFalse(row["push_started"])
        np.testing.assert_array_equal(refs[192:366], self.first["cancel"])

    def test_second_refusal(self):
        row, refs, frames = self.simulate(lost=True)
        self.assertEqual(frames, [252])
        self.assertFalse(row["push_started"])
        self.assertFalse(row["plan"]["ok"])
        np.testing.assert_array_equal(refs[252:], np.tile(self.hover, (188, 1)))

    def test_second_cancel(self):
        row, refs, frames = self.simulate(veto=2)
        self.assertEqual(frames, [252])
        self.assertEqual(row["gate"]["step"], 340)
        self.assertFalse(row["push_started"])
        np.testing.assert_array_equal(refs[340:410], self.second["cancel"])
        np.testing.assert_array_equal(refs[410:], np.tile(self.hover, (30, 1)))

    def test_contact_brake(self):
        row, refs, frames = self.simulate(alarm=195)
        self.assertEqual(frames, [])
        self.assertFalse(row["push_started"])
        self.assertEqual(row["alarms"][0][0], 195)
        self.assertEqual(row["reposition"]["status"], "stopped")
        np.testing.assert_array_equal(refs[195:], np.tile(refs[195], (245, 1)))
