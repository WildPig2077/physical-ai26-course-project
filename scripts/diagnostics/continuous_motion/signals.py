"""Fixed joint trajectories for the isolated seven-axis interface check."""

import json
from pathlib import Path

import numpy as np

REFERENCE = json.loads(Path(__file__).with_name("reference.json").read_text())
HZ = 60
CLOSE, OPEN = 54, 198
T = np.arange(-CLOSE, 243) / HZ
OFFSETS = (0, -2, 2)


def suites(name):
    if name == "baseline":
        return [["A", "B", "C"]]
    if name == "timing":
        steps = [
            f"{source}_{k * sign}"
            for k in (1, 2, 3, 6, 12)
            for source, sign in [("lag", 1), ("arm", 1), ("jaw", 1), ("jaw", -1)]
        ]
        return [["A", "B", *steps, "rate_2", "rate_3", "rate_4"]]
    modes = [(f"J{i}", sign) for i in range(1, 8) for sign in (1, -1)]
    modes += [("noise", 1), ("drift", 1), ("ripple", 1), ("drift", -1)]
    return [
        ["A", "B"]
        + [
            f"{kind}_{sign * deg:g}"
            for kind, sign in modes[g::6]
            for deg in (0.05, 0.1, 0.25, 0.5, 1, 2)
        ]
        for g in range(6)
    ]


CASES = {
    "stop": (0, 0.6, 0),
    "move": (0.01, 0.6, 0),
    "fast": (0.03, 0.6, 0),
    "now": (0, 0, 0),
    "early": (0, 0.15, 0),
    "release": (0, 0.6, 0.05),
    "quick": (0, 0.6, 0.12),
    "both": (0.01, 0.15, 0.05),
    "all": (0.01, 0, 0.05),
    "rush": (0, -0.135, 0),
    "miss": (0, -0.30, 0),
    "flow": (0.01, 0, 0),
}


def physical_trials():
    for folder, offsets, cases in [
        ("grip-test", [0], "stop all release move early now fast quick rush both"),
        ("grip-offset", [-2, 2], "stop all miss"),
        ("grip-flow", OFFSETS, "flow"),
    ]:
        tags = cases.split()
        for rep, dx in enumerate(offsets):
            for i in range(3):
                for tag in tags[rep:] + tags[:rep]:
                    if tag != "miss" or rep == 0:
                        yield folder, i, rep, dx, tag


def reference(i, case="flow", folder="grip-flow"):
    from scipy.interpolate import CubicSpline

    vx, delay, vr = CASES[case]
    knots = (
        REFERENCE[i]["knots"]
        if folder == "grip-flow"
        else json.loads(Path(__file__).with_name("control_knots.json").read_text())[
            folder
        ][i]
    )
    lift, carry, sweep, release = knots
    L = CubicSpline(np.linspace(0, 1, 9), lift)
    C = CubicSpline(np.linspace(0, 1, 21), carry)
    X = CubicSpline([-0.018, 0, 0.018], sweep)
    Y = CubicSpline([-0.055, 0, 0.055], release)

    def smooth(t):
        u = np.clip(t, 0, 1)
        return u**3 * (10 - 15 * u + 6 * u * u)

    flow = case == "flow"
    t = T if flow else np.arange(-CLOSE, 396) / HZ
    a = smooth(t - delay)
    b = smooth((t - (0.70 if flow else 1.65)) / 2)
    x = vx * 0.32 * np.sin(np.clip((t - 0.12) / 0.32, -np.pi / 2, np.pi / 2))
    y = vr * 0.32 * np.sin(np.clip((t - 5.02) / 0.32, -np.pi / 2, np.pi / 2))
    pos = (
        L(a)
        + C(b)
        - C(0)
        + (X(x) - X(0)) * (1 - a[:, None])
        + (Y(y) - Y(0)) * b[:, None]
    )
    gripper = np.where((t >= 0) & (t < (2.4 if flow else 4.95)), -1.0, 1.0)
    return np.column_stack((pos, gripper)).astype("f"), np.gradient(
        pos, 1 / HZ, axis=0
    ).astype("f")


def scenario(label, action):
    """All perturbations to eight-axis inputs only. Units are physical ticks or degrees."""
    if action.ndim != 2 or action.shape[1] != 8:
        raise ValueError("Expected a single [time,8] array")
    result = action.copy()
    k = np.arange(len(result))
    if label in ("A", "B", "C"):
        return result
    kind, value = label.split("_")
    if kind in ("lag", "arm", "jaw", "rate"):
        n = int(value)
        source = k // n * n if kind == "rate" else np.clip(k - n, 0, len(k) - 1)
        if kind != "jaw":
            result[:, :7] = action[source, :7]
        if kind != "arm":
            result[:, 7] = action[source, 7]
    else:
        amp = np.deg2rad(float(value))
        if kind.startswith("J"):
            result[:, int(kind[1:]) - 1] += np.float32(amp)
        elif kind == "noise":
            result[:, :7] += amp * np.random.default_rng(39).standard_normal(
                (len(k), 7)
            )
        elif kind == "drift":
            result[:, :7] += (
                amp
                * (np.minimum(k / OPEN, 1)[:, None])
                * np.array([1, -1, 1, -1, 1, -1, 1])
            )
        elif kind == "ripple":
            result[:, :7] += (
                amp
                * np.sin(2 * np.pi * 6 * k / HZ)[:, None]
                * np.array([1, -1, 1, -1, 1, -1, 1])
            )
        else:
            raise ValueError(label)
    return result
