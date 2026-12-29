"""CPU-only checks. Composed mesh tests additionally require usd-core."""

from pathlib import Path

import numpy as np
import pytest

from scripts.diagnostics import house_fallen_audit as audit
from scripts.diagnostics import house_fallen_pose as fp
from scripts.diagnostics import house_fallen_start as run

ROOT = Path(__file__).resolve().parents[1]


CASES = fp.MODES + ("red_upright", "green_upright")
YAW = [-180.0, -37.0, 0.0, 45.0, 90.0, 135.0, 179.0, 180.0, 270.0, 359.8]
XY = (3.235, 0.851)
TABLE = 0.364


def matrix(q):
    w, x, y, z = np.array(q, float) / np.linalg.norm(np.array(q, float))
    return np.array(
        [
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ]
    )


@pytest.mark.parametrize("mode", CASES)
def test_frame(mode):
    a = 2**-0.5
    # World-Z components of local X (span), Y (width), Z (up).
    expected = {
        "red_left": [a, 0, -a],
        "red_right": [-a, 0, -a],
        "red_ridge": [0, 0, -1],
        "green_left": [0, 1, 0],
        "green_right": [0, -1, 0],
        "green_upside_down": [0, 0, -1],
    }
    for yaw in YAW:
        g = fp.target(mode, XY, yaw)
        block, q, pos = g["block"], g["quat_wxyz"], g["root_m"]
        offset, span, _, _ = fp.FRAME[block]
        R = matrix(q)
        np.testing.assert_allclose((pos + R @ offset)[:2], XY, atol=1e-12, rtol=0.0)
        angle = np.radians(yaw)
        axis = (R @ span)[:2]
        np.testing.assert_allclose(axis / np.linalg.norm(axis), [np.cos(angle), np.sin(angle)], atol=1e-10)
        report = fp.errors(g, pos, -np.asarray(q))
        np.testing.assert_allclose(
            [report["long_z"], report["width_z"], report["up_z"]], expected.get(mode, [0, 0, 1]), atol=2e-6
        )
        assert report["bottom_gap_mm"] == pytest.approx(0.001, abs=1e-9)
        assert abs(report["directed_yaw_error_deg"]) < 1e-9
        assert abs(report["orientation_error_deg"]) < 1e-9
        # Move the root down by 1 mm. A negative signed gap must be visible.
        buried = fp.errors(g, np.subtract(pos, [0.0, 0.0, 0.001]), q)
        assert buried["bottom_gap_mm"] == pytest.approx(-0.999, abs=1e-9)


def usd_meshes(block):
    """Read the composed USD independently. Actor reset replaces root rotation but retains scale."""
    pytest.importorskip("pxr.Usd")
    from pxr import Usd, UsdGeom

    path = ROOT / "packages/simulator/assets/scenes/living_room/objects"
    path /= "Triangle/Triangle.usd" if block == "red_block" else "Bridge/BridgeCompound.usda"
    stage = Usd.Stage.Open(str(path))
    root = stage.GetDefaultPrim()
    cache = UsdGeom.XformCache()
    scale = np.linalg.norm(np.asarray(cache.GetLocalToWorldTransform(root))[:3, :3], axis=1)
    chunks, colliders = [], []
    for prim in stage.Traverse():
        if not prim.IsA(UsdGeom.Mesh):
            continue
        relative, reset = cache.ComputeRelativeTransform(prim, root)
        assert not reset
        transform = np.asarray(relative)
        points = np.asarray(UsdGeom.Mesh(prim).GetPointsAttr().Get(), dtype=float)
        vertices = (points @ transform[:3, :3] + transform[3, :3]) * scale
        chunks.append(vertices)
        if prim.GetAttribute("physics:collisionEnabled").Get():
            assert prim.GetAttribute("physics:approximation").Get() == "convexHull"
            colliders.append(vertices)
    assert len(colliders) == (1 if block == "red_block" else 8)
    return np.vstack(colliders), np.vstack(chunks)


@pytest.mark.parametrize("block", ["red_block", "green_block"])
def test_float32_against_usd(block):
    collision, all_vertices = usd_meshes(block)
    approximate = fp.world_vertices(block, np.zeros(3), [1.0, 0.0, 0.0, 0.0])
    assert collision.shape == approximate.shape
    # The original Plane_001 child translation contributes 2.98 nm on the red Y axis.
    dist = np.linalg.norm(approximate[:, None] - collision[None], axis=-1)
    assert max(dist.min(0).max(), dist.min(1).max()) < 3e-9
    for mode in CASES:
        if not mode.startswith(block.split("_")[0]):
            continue
        gaps = []
        for yaw in YAW:
            goal = fp.target(mode, XY, yaw)
            R = matrix(np.asarray(goal["quat_wxyz"], np.float32))
            root = np.array(goal["root_m"], np.float32)
            for raw in (all_vertices, collision):
                world = root + raw @ R.T
                gaps.append((world[:, 2].min() - TABLE) * 1e6)
            close = world[:, 2] < TABLE + 1.5e-6
            assert close.sum() >= 4 if mode != "red_ridge" else close.sum() == 2
            if mode.startswith("red_"):
                offset, x, z, _ = fp.FRAME[block]
                local = collision[close] - offset
                if mode in ("red_left", "red_right"):
                    sign = -1 if mode == "red_left" else 1
                    np.testing.assert_allclose(
                        np.sort(sign * (local @ x)), [0, 0, 0.035355, 0.035355], atol=1e-6
                    )
                elif mode == "red_ridge":
                    assert np.all(local @ z > 0.01767)
                else:
                    assert np.all(local @ z < -0.01767)
        assert min(gaps) > 0.95 and max(gaps) < 1.05
        print(mode, "min..max gap (um)", round(min(gaps), 5), round(max(gaps), 5))


def test_reject_unknown_or_invalid():
    with pytest.raises(ValueError):
        fp.target("unknown", XY, 45.0)
    with pytest.raises(ValueError):
        fp.target("red_ridge", XY, np.nan)
    with pytest.raises(ValueError):
        fp.target("green_right", [0.0], 45.0)


def test_paired_layouts_and_modes():
    specs = list(run.specifications())
    assert len(specs) == len({s["name"] for s in specs}) == 27
    for family in (0, 5, 10):
        group = [s for s in specs if s["family"] == family]
        assert len(group) == len({s["condition"] for s in group}) == 9
        assert len({s["family_seed"] for s in group}) == 1
        for obj in run.BLOCKS:
            goals = [s["goals"][obj] for s in group]
            assert len({(*g["center_m"][:2], g["yaw_deg"]) for g in goals}) == 1
        assert {g["mode"] for s in group for g in s["goals"].values()} == set(CASES)


def test_support_window_and_tipping_are_independent():
    obj = "red_block"
    samples = []
    for step in range(1, 126):
        block = dict(
            orientation_error_deg=10.0,
            xy_error_mm=0.0,
            tilt_deg=180.0,
            bottom_gap_mm=0.0,
            speed_mm_s={5: 45.0, 95: 20.0, 96: 1.0}.get(step, 0.0),
        )
        samples.append(
            dict(
                step=step,
                blocks={obj: block},
                forces_N={"roof_on_table_z_N": float(step > 5)},
                table_points={obj: dict(points=0)},
                hand_N={"panda_hand": {obj: 0.0}},
            )
        )
    report = audit.observed(samples, obj)
    assert report["supported_steps_6_125"] == 120
    assert report["first_over_10deg"] is None
    assert report["warmup_peak_speed_mm_s"] == 45 and report["last30_peak_speed_mm_s"] == 1
    samples[37]["blocks"][obj]["orientation_error_deg"] = 10.01
    tipped = audit.observed(samples, obj)
    assert tipped["first_over_10deg"] == 38 and tipped["supported_steps_6_125"] == 120
    for i in (5, 124):
        samples[i]["forces_N"]["roof_on_table_z_N"] = 0.0
    assert audit.observed(samples, obj)["supported_steps_6_125"] == 118


@pytest.mark.parametrize("steps", [list(range(1, 125)), [*range(1, 125), 124]])
def test_reject_missing_or_repeated_step(steps):
    zero = dict(step=0, forces_N=None, hand_N=None, table_points=None)
    with pytest.raises(ValueError, match="Missing or repeated"):
        audit.check_clocks(dict(start={}, step_zero=zero, samples=[dict(step=s) for s in steps]))


def test_reject_nonfinite_or_incomplete_forces():
    forces = dict.fromkeys((*audit.CONTACTS, "roof_bridge_norm_N"), 0.0)
    hand = {k: dict.fromkeys(("table", *run.BLOCKS), 0.0) for k in audit.HANDS}
    patches = {k: dict(points=0, min_separation_mm=None, max_point_force_N=0.0) for k in run.BLOCKS}
    sample = dict(forces_N=forces, hand_N=hand, table_points=patches)
    audit.check_contacts(sample)
    forces["roof_on_table_z_N"] = np.nan
    with pytest.raises(ValueError, match="Missing forces"):
        audit.check_contacts(sample)
    forces["roof_on_table_z_N"] = 0.99
    del hand["panda_rightfinger"]
    with pytest.raises(ValueError, match="Contact probes"):
        audit.check_contacts(sample)


def test_new_capture_manifest_and_public_csv(tmp_path):
    specs = list(run.specifications())
    modules = (run, fp, run.reset, run.reset.pilot, run.reset.replay)
    sources = {Path(m.__file__).name: run.digest(Path(m.__file__)) for m in modules}
    run.save(
        tmp_path / "plan.json",
        dict(
            seed=run.SEED,
            families=run.FAMILIES,
            step_hz=60,
            camera_hz=30,
            warmup=5,
            hold=120,
            specs=specs,
            source_sha256=sources,
        ),
    )
    run.save(
        tmp_path / "summary.json",
        dict(
            task=run.reset.paired.TASK,
            aa=2,
            dt_s=1 / 60,
            plan_sha256=run.digest(tmp_path / "plan.json"),
            results=[{} for _ in specs],
            startup_sha256=run.digest(audit.SIM / "startup.py"),
            geometry_sha256=run.digest(audit.SIM / "success.py"),
        ),
    )
    assert audit.manifest(tmp_path)[0] == specs
    path = tmp_path / "evidence.csv"
    rows = [dict(case="example", first_over_10deg=None)]
    audit.csv_report(path, rows)
    audit.csv_report(path, rows)
    rows[0]["first_over_10deg"] = 38
    with pytest.raises(ValueError, match="Existing CSV differs"):
        audit.csv_report(path, rows)
