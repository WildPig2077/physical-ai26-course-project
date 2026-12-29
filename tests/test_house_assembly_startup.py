"""CPU tests for deterministic case resets, without loading Isaac Sim."""

import copy
import json
import math
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

torch = pytest.importorskip("torch")

ROOT = Path(__file__).resolve().parents[1]
SIM = ROOT / "packages/simulator/src/simulator"
JOINTS = runpy.run_path(str(SIM / "__init__.py"))["FRANKA_JOINT_NAMES"]
TEXTS = {
    "name": "pick up the triangle and stack it on top of the bridge.",
    "color": "pick up the red object and stack it on top of the green object.",
}
DEFAULT = dict(green_xy=[3.298, 0.835], red_xy=[3.41, 0.928], lighting=[5000., 5600.], instruction=TEXTS["name"])


class _Scene(dict):
    pass


class _Attribute:
    def __init__(self):
        self.value = None

    def Set(self, value):
        self.value = value
        return True

    def Get(self):
        return self.value


class _Light(dict):
    def GetAttribute(self, key):
        return self.setdefault(key, _Attribute())


class _Block:
    def __init__(self, n, z):
        self.data = SimpleNamespace(default_root_state=torch.tensor([[3., 0.86, z, 1., 0., 0., 0.] + [0.]*6]*n))

    def write_root_pose_to_sim(self, pose):
        self.data.root_pos_w = pose[:, :3].clone()
        self.data.root_quat_w = pose[:, 3:7].clone()

    def write_root_velocity_to_sim(self, vel):
        self.data.root_lin_vel_w = vel[:, :3].clone()
        self.data.root_ang_vel_w = vel[:, 3:].clone()


class _Env:
    def __init__(self, n=1):
        self.num_envs = n
        self.scene = _Scene(green_block=_Block(n, .405), red_block=_Block(n, .375))
        self.scene.env_origins = torch.zeros(n, 3)
        self.scene.env_origins[:, 1] = torch.arange(n)*15.
        self.scene.lights = [_Light() for _ in range(n)]
        self.cfg = SimpleNamespace(
            decimation=1, min_object_distance=.09, reference_text=TEXTS.get,
            reference_weights={"name": .99, "color": .01},
            task_text=lambda env, i: TEXTS[env.object_reference_forms[i]],
        )
        home = torch.tensor([[0., -.78, 0., -2.36, 0., 1.57, .78, .04, .04]]*n)
        self.scene["robot"] = SimpleNamespace(
            data=SimpleNamespace(joint_names=JOINTS, default_joint_pos=home, default_joint_vel=torch.zeros_like(home)),
            set_joint_position_target=lambda x: setattr(self, "target", x.clone()),
            set_joint_velocity_target=lambda x: setattr(self, "velocity_target", x.clone()),
        )
        self.calls = []
        self.terms = {}
        for key in ("reset_objects_apart", "randomize_light", "choose_object_references"):
            # Isaac Lab resolves classes to instances but ordinary functions retain __name__.
            func = SimpleNamespace(__name__=key) if not self.terms else type(key, (), {})()
            self.terms[str(len(self.terms))] = SimpleNamespace(func=func, params={"random": True})
        self.event_manager = SimpleNamespace(
            active_terms={"reset": list(self.terms)}, get_term_cfg=self.terms.get, set_term_cfg=self.terms.__setitem__,
        )

    def reset(self, *, seed):
        self.seed = seed
        robot = self.scene["robot"].data
        robot.joint_pos = robot.default_joint_pos.clone()
        robot.joint_vel = robot.default_joint_vel.clone()
        for term in self.terms.values():
            term.func(self, torch.arange(self.num_envs), **term.params)
        self.first_render = self.scene["green_block"].data.root_pos_w.clone()

    def step(self, action):
        self.calls.append(action.clone())
        self.scene["robot"].data.joint_pos[:, 2] += .01
        stopped = torch.zeros(self.num_envs, dtype=torch.bool)
        return None, None, stopped, stopped, {}


@pytest.fixture
def startup(monkeypatch):
    def zero(env):
        env.count = 0

    monkeypatch.setitem(sys.modules, "simulator", SimpleNamespace(FRANKA_JOINT_NAMES=JOINTS))
    monkeypatch.setitem(sys.modules, "simulator.tasks.house_assembly.success", SimpleNamespace(reset_stability_counter=zero))
    monkeypatch.setitem(sys.modules, "simulator.utils.scene_factors",
                        SimpleNamespace(env_prims=lambda scene, name, ids: [scene.lights[i] for i in ids]))
    return SimpleNamespace(**runpy.run_path(str(SIM / "tasks/house_assembly/startup.py")))


def test_multiple_slots_and_no_teacher_data(startup):
    env = _Env(2)
    old = dict(env.terms)
    cases = [dict(DEFAULT, joint_pos=[123]*9, action=[44]*8),
             dict(DEFAULT, green_xy=[3.421, .855], red_xy=[3.303, .901],
                  lighting=[5098.5, 5312.5], instruction=TEXTS["color"])]
    before = copy.deepcopy(cases)
    seen = []
    result = startup.reset_cases(env, cases, seed=91, on_step=lambda e: seen.append(len(e.calls)))
    assert cases == before
    assert env.seed == 91 and seen == [1, 2, 3, 4, 5] and env.count == 0
    assert all(env.terms[k] is v for k, v in old.items())
    assert torch.equal(env.target, env.scene["robot"].data.default_joint_pos)
    assert torch.count_nonzero(env.velocity_target) == 0
    assert all(torch.equal(a[:, :7], env.target[:, :7]) and bool((a[:, 7] == 1.).all()) for a in env.calls)
    for i, (case, state) in enumerate(zip(cases, result, strict=True)):
        assert state["reset"]["joint_pos"][2] == 0.
        assert state["joint_pos"][2] == pytest.approx(.05)
        assert state["joint_vel"] == [0.]*9
        assert state["warmup_steps"] == 5 and state["seed"] == 91
        assert state["lighting"] == case["lighting"] and state["instruction"] == case["instruction"]
        assert state["object_position"]["red_block"] == pytest.approx(case["red_xy"] + [.375], abs=1e-6)
        assert state["object_position"]["green_block"] == pytest.approx(case["green_xy"] + [.405], abs=1e-6)
        assert env.first_render[i, 1].item() == pytest.approx(case["green_xy"][1] + 15*i)
    json.dumps(result, allow_nan=False)


def test_diagnostic_start_never_steps(startup):
    env = _Env()
    state = startup.reset_case(env, DEFAULT, seed=0, warmup_steps=0)
    assert not env.calls and state["warmup_action"] is None
    assert state["joint_pos"] == state["reset"]["joint_pos"]


@pytest.mark.parametrize("field,value", [
    ("lighting", [5000, float("nan")]), ("green_xy", [3.3]), ("red_xy", [3.301, .835]),
    ("instruction", "not the task"), ("lighting", [-100., 5000.]),
])
def test_invalid_case_rejected_prior_to_reset(startup, field, value):
    env = _Env()
    with pytest.raises(ValueError):
        startup.reset_case(env, dict(DEFAULT, **{field: value}), seed=1)
    assert not hasattr(env, "seed")


def test_catches_wrong_lighting_after_warmup(startup):
    env = _Env()

    def change(e):
        e.scene.lights[0].GetAttribute("inputs:intensity").Set(7000)

    with pytest.raises(RuntimeError, match="Lighting readback"):
        startup.reset_case(env, DEFAULT, seed=42, on_step=change)


def test_restores_randomizers_on_failure(startup):
    env = _Env()
    old = dict(env.terms)

    def fail(**kwargs):
        raise RuntimeError("simulator reset failed")

    env.reset = fail
    with pytest.raises(RuntimeError, match="simulator reset failed"):
        startup.reset_case(env, DEFAULT, seed=1)
    assert all(env.terms[k] is v for k, v in old.items())


def test_refuses_wrong_slot_count_and_unknown_randomizers(startup):
    with pytest.raises(ValueError, match="one case"):
        startup.reset_case(_Env(2), DEFAULT, seed=1)
    env = _Env()
    env.terms["1"].func = object()
    with pytest.raises(RuntimeError, match="Missing House Assembly"):
        startup.reset_case(env, DEFAULT, seed=1)
    assert not hasattr(env, "seed")


def test_all_fixed_development_cases_have_valid_inputs(startup):
    env = _Env()
    split = json.loads((ROOT / "docs/advanced-level/splits/dev_cases.json").read_text())
    for case in split["cases"]:
        state = startup.reset_case(env, case, seed=split["seed"])
        assert state["lighting"] == case["lighting"] and state["instruction"] == case["instruction"]


def test_home_action_tracks_configured_j2_without_aliasing(startup):
    assert math.degrees(startup.HOME_J2_RAD) == pytest.approx(-34)
    assert math.degrees(startup.LEGACY_J2_RAD) == pytest.approx(-45)
    env = _Env(2)
    robot = env.scene["robot"].data
    robot.default_joint_pos[:, 1] = torch.tensor([startup.HOME_J2_RAD, startup.LEGACY_J2_RAD])
    target = startup.home_action(env)
    assert target.shape == (2, 8)
    assert target[:, 1].tolist() == pytest.approx([math.radians(-34), math.radians(-45)])
    target.zero_()
    assert robot.default_joint_pos[0, 1].item() == pytest.approx(math.radians(-34))


def test_cleanup_after_failed_usd_write_and_retry(startup):
    env = _Env()
    old = dict(env.terms)
    env.scene.lights[0].GetAttribute("inputs:colorTemperature").Set = lambda value: False
    with pytest.raises(RuntimeError, match="Cannot set rect_light"):
        startup.reset_case(env, DEFAULT, seed=5)
    assert all(env.terms[k] is v and v.params == {"random": True} for k, v in old.items())
    assert not env.calls
    env.scene.lights[0] = _Light()
    state = startup.reset_case(env, DEFAULT, seed=6)
    assert state["seed"] == 6 and state["lighting"] == DEFAULT["lighting"]
    assert all(env.terms[k] is v for k, v in old.items())


def test_reject_unexpected_warmup_reset(startup):
    env = _Env()
    old = dict(env.terms)
    env.step = lambda _: (None, None, torch.tensor([False]), torch.tensor([True]), {})
    with pytest.raises(RuntimeError, match="Unexpected episode termination"):
        startup.reset_case(env, DEFAULT, seed=42)
    assert all(env.terms[k] is v for k, v in old.items())


@pytest.mark.parametrize("kwargs", [{"warmup_steps": 4}, {"warmup_steps": 6}, {"seed": -1}, {"seed": None}])
def test_invalid_warmup_or_seed_is_rejected_before_reset(startup, kwargs):
    env = _Env()
    with pytest.raises(ValueError):
        startup.reset_case(env, DEFAULT, **{"seed": 1, **kwargs})
    assert not hasattr(env, "seed")


def test_wrong_scene_or_instruction_fails_closed(startup):
    env = _Env()
    env.cfg.task_text = lambda env, i: TEXTS["color"]
    with pytest.raises(RuntimeError, match="Instruction readback"):
        startup.reset_case(env, DEFAULT, seed=42)
    assert not env.calls
    env = _Env()
    original = env.reset

    def shift_object(**kwargs):
        original(**kwargs)
        env.scene["green_block"].data.root_pos_w[0, 0] += .01

    env.reset = shift_object
    with pytest.raises(RuntimeError, match="reset position mismatch"):
        startup.reset_case(env, DEFAULT, seed=42)
    assert not env.calls
