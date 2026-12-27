"""Run the real task, recorder and eval predicates without launching Isaac Sim."""

import ast
import json
import os
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

torch = pytest.importorskip("torch")
ROOT = Path(__file__).resolve().parents[1]
SIM = ROOT / "packages/simulator/src/simulator"
TASK = SIM / "tasks/toy_blocks_collection"
BLOCKS = ("green_block", "blue_block", "red_block")


def load_function(path, name, **namespace):
    # Importing the full scripts starts Kit. Only execute the named function.
    tree = ast.parse(path.read_text(encoding="utf-8"))
    function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    namespace["torch"] = torch
    exec(compile(ast.Module([function], []), str(path), "exec"), namespace)
    return namespace[name], tree


@pytest.fixture
def predicates(monkeypatch):
    lab = Path(os.getenv("ISAACLAB_ROOT", ROOT / "dependencies/IsaacLab"))
    math_file = lab / "source/isaaclab/isaaclab/utils/math.py"
    if not math_file.exists():
        pytest.skip("Initialize dependencies/IsaacLab or set ISAACLAB_ROOT")
    math = SimpleNamespace(**runpy.run_path(str(math_file)))
    monkeypatch.setitem(sys.modules, "isaaclab.utils.math", math)
    shared = runpy.run_path(str(TASK / "success.py"))
    monkeypatch.setitem(sys.modules, "simulator.tasks.toy_blocks_collection.success", SimpleNamespace(**shared))
    monkeypatch.setitem(sys.modules, "leisaac.datagen.state_machine.base", SimpleNamespace(StateMachineBase=object))
    sm = runpy.run_path(str(SIM / "datagen/state_machine/toy_blocks_collection.py"))
    machine = sm["ToyBlocksCollectionStateMachine"]()

    def predicate(path):
        namespace = dict(shared, SceneEntityCfg=lambda name: SimpleNamespace(name=name))
        func, tree = load_function(path, "toys_in_box", **namespace)
        term = next(n for n in ast.walk(tree) if isinstance(n, ast.Call) and
                    any(k.arg == "func" and getattr(k.value, "id", None) == "toys_in_box" for k in n.keywords))
        params = next(k.value for k in term.keywords if k.arg == "params")
        kwargs = eval(compile(ast.Expression(params), str(path), "eval"), namespace)
        return lambda env: func(env, **kwargs)

    return machine, predicate(TASK / "toy_blocks_collection_env_cfg.py"), predicate(ROOT / "eval/toy_blocks_collection_eval.py")


class Scene(dict):
    pass


def make_env(n):
    scene = Scene()
    scene.env_origins = torch.zeros(n, 3)
    for name in (*BLOCKS, "storage_box"):
        data = SimpleNamespace(root_pos_w=torch.zeros(n, 3), root_quat_w=torch.tensor([[1., 0., 0., 0.]]).repeat(n, 1))
        scene[name] = SimpleNamespace(data=data)
    for name in BLOCKS:
        scene[name].data.root_pos_w[:, 2] = 0.05
    return SimpleNamespace(scene=scene, num_envs=n, device="cpu")


def compare(predicates, env):
    machine, task, public = predicates
    result = machine.success_mask(env)
    assert torch.equal(result, public(env))
    assert torch.equal(result, task(env))
    return result


def test_rotated_box_and_recording(predicates, capsys):
    machine = predicates[0]
    env = make_env(4)
    env.scene["storage_box"].data.root_quat_w[:] = torch.tensor([0.5**0.5, 0., 0., 0.5**0.5])
    env.scene["red_block"].data.root_pos_w[:] = torch.tensor([
        [0.11, 0, 0.05], [0, 0.13, 0.05], [0, 0, 0.05], [0, 0, 0],
    ])
    expected = [False, True, True, False]
    assert compare(predicates, env).tolist() == expected
    sent = []
    env.recorder_manager = SimpleNamespace(exported_successful_episode_count=0)
    env.reset = lambda: sent.append("reset")
    finish, _ = load_function(ROOT / "scripts/datagen/generate.py", "_on_episode_done",
                              json=json, auto_terminate=lambda env, mask: sent.append(mask))
    args = SimpleNamespace(record=True, audit_toy_blocks=True)
    _, _, recording, done, successes = finish(
        env, machine, args, range(4), 1, 0, 0, True,
        attempt_log=None, round_step=0, stage=None, fallen_envs=set(),
    )
    assert done and not recording and successes == expected
    assert sent[0].tolist() == expected
    assert sent[1:] == ["reset", False]
    log = capsys.readouterr().out.split("[toy-blocks-audit] ")[1].splitlines()[0]
    assert json.loads(log) == dict(first_attempt=1, legacy=[True, False, True, True],
                                   box_frame=expected, false_accepts=2, false_rejects=1)


def test_early_failure_only_checks_placed_blocks(predicates):
    machine = predicates[0]
    env = make_env(1)
    env.scene["storage_box"].data.root_quat_w[:] = torch.tensor([0.5**0.5, 0., 0., 0.5**0.5])
    env.scene["green_block"].data.root_pos_w[:] = torch.tensor([0., 0.13, 0.05])
    env.scene["blue_block"].data.root_pos_w[:] = torch.tensor([0.11, 0., 0.05])
    # Green is inside after rotation. Blue is outside but is only checked after placement.
    for index, expected in enumerate((False, False, True)):
        machine._current_object_idx = index
        assert machine.check_early_failure(env) is expected


@pytest.mark.parametrize("name", BLOCKS)
def test_open_boundaries(predicates, name):
    env = make_env(18)
    for axis, limits in enumerate(((-0.1425, 0.1332), (-0.0959, 0.0932), (0.0, 0.11))):
        for side, limit in enumerate(limits):
            start = 6 * axis + 3 * side
            delta = 1e-5 if side == 0 else -1e-5
            env.scene[name].data.root_pos_w[start:start + 3, axis] = torch.tensor([limit + delta, limit, limit - delta])
    assert compare(predicates, env).tolist() == [True, False, False] * 6


def test_translated_and_tilted_batch(predicates):
    env = make_env(128)
    gen = torch.Generator().manual_seed(17)
    env.scene.env_origins.uniform_(-15, 15, generator=gen)
    box = env.scene["storage_box"].data
    box.root_pos_w = env.scene.env_origins + torch.tensor([3., 1., 0.3])
    box.root_quat_w = torch.nn.functional.normalize(torch.randn(128, 4, generator=gen))
    for name in BLOCKS:
        env.scene[name].data.root_pos_w = box.root_pos_w + torch.empty(128, 3).uniform_(-0.08, 0.08, generator=gen)
    mask = compare(predicates, env)
    assert mask.any() and not mask.all()
