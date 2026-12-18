"""Check that a diagnostic round snapshots poses before reset, including aborted attempts."""

import json
import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest

np = pytest.importorskip("numpy")
ROOT = Path(__file__).resolve().parents[1]
probe_module = runpy.run_path(str(ROOT / "packages/simulator/src/simulator/datagen/bridge_probe.py"))


def test_bridge_probe(capsys):
    view = SimpleNamespace(
        get_masses=lambda: np.array([0.1]),
        get_inertias=lambda: np.eye(3).reshape(1, 9),
        get_coms=lambda: np.zeros((1, 7)),
        get_material_properties=lambda: np.ones((1, 8, 3)),
    )
    scene = {name: SimpleNamespace(data=SimpleNamespace(root_link_pose_w=np.zeros((1, 7))), root_physx_view=view)
             for name in probe_module["OBJECTS"]}
    scene["robot"] = object()
    env = SimpleNamespace(scene=scene)
    sm = SimpleNamespace(
        grasp_xy_offsets={"green_block": (-0.005, -0.01)}, _events_dt=[2] * 8,
        _ee_pos_w=lambda robot: np.ones((1, 3)), _gripper_down_yaw_w=np.array([0.25]),
    )
    term = SimpleNamespace(func=lambda env, success: np.array([success]), params={"success": False})
    probe = probe_module["BridgeProbe"]("test", 17, term)
    for attempt, count in enumerate([8, 2], 1):
        pose = scene["green_block"].data.root_link_pose_w
        pose[0, 2] = 0.45
        probe.start(env, sm, attempt)
        for sm._event in range(count):
            for sm._step_count in range(2):
                pose[0, 2] = 10 * sm._event + sm._step_count
                probe.after_step(env, sm)
        probe.finish(env)
        assert not probe.active
        record = json.loads(capsys.readouterr().out.removeprefix("[bridge-probe] "))
        assert record["attempt"] == attempt
        assert record["initial"]["green_block"][2] == 0.45
        assert record["final"]["green_block"][2] == 10 * (count - 1) + 1
        assert record["task_success"] is False
        assert record["physics"]["green_block"]["mass"] == 0.1
        assert list(record["phases"]) == list(probe_module["PHASES"][:count])
        assert record["phases"]["approach"]["bridge"][2] == 11
