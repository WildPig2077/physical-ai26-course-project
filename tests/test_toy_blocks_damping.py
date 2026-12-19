"""Guard the toy-block controller against reintroducing per-task damping overrides."""

import ast
from pathlib import Path


def test_toy_blocks_uses_shared_joint_damping():
    root = Path(__file__).resolve().parents[1]
    source = root / "packages/simulator/src/simulator/datagen/state_machine/toy_blocks_collection.py"
    tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
    overrides = [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "write_joint_damping_to_sim"
    ]
    assert not overrides, f"Use the shared Franka damping instead of overriding it at lines {overrides}"
