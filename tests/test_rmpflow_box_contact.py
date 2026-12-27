"""Small in-memory V3 fixtures. The archived physics traces are not required."""

import io
import runpy
from pathlib import Path
from zipfile import ZipFile

import pytest

np = pytest.importorskip("numpy")
Rotation = pytest.importorskip("scipy.spatial.transform").Rotation
CHECK = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/diagnostics/check_rmpflow_box_contact.py"))


@pytest.fixture
def trace():
    n = 62
    obj = np.zeros((n, 4, 7))
    obj[:, :, 3] = 1  # wxyz
    obj[:, :3, 2] = 0.05
    obj[2:, :, 0] = 0.16  # all four objects move together on first arm-box contact
    force = np.zeros((n, 3, 4, 3))
    force[1, 0, 1, 0] = 1  # palm vs blue does not count as arm vs box
    force[2, 2, 3, 0] = 1
    force[6, 1:, 3, 1] = 0.2
    force[7, 1:, 0, 2] = 0.01
    phase = np.full(n, "pick", dtype="U6")
    phase[4:6], phase[6:8], phase[10:12], phase[12:] = "close", "place", "place", "open"
    return dict(
        obj=obj, seed=17, phase=phase, index=np.where(np.arange(n) < 8, 0, 2),
        pf=force, success=np.ones(n, dtype=bool), goal=np.zeros((n, 7)), hand=np.zeros((n, 7)),
        body_names=np.array(["panda_hand", "panda_leftfinger", "panda_rightfinger"]),
    )


def test_contact_and_pre_step_references(trace):
    summary, steps = CHECK["measure"](trace)
    assert summary["hit_step"] == 3 and summary["arm_box_steps"] == 2
    assert steps["box_contact_links"][2] == "panda_rightfinger"
    assert summary["green_phase_dual_box_steps"] == summary["green_phase_dual_green_steps"] == 1
    assert summary["after_30_mm"] == summary["after_60_mm"] == 160
    assert summary["red_old_margin_mm"] == pytest.approx(-17.5)
    assert summary["red_updated_margin_mm"] == pytest.approx(21.9)


def test_rotated_box_and_open_bounds():
    obj = np.zeros((2, 4, 7))
    obj[:, :3, 2] = 0.05
    obj[0, :3, :2] = [[0.12, 0], [0, 0.12], [0, 0]]
    obj[1, 0, 0], obj[1, 1, 1], obj[1, 2, 2] = -0.1425, 0.0932, 0.11
    flags = CHECK["block_flags"](obj, Rotation.from_euler("z", [[90], [0]], degrees=True))
    assert flags.tolist() == [[False, True, True], [False, False, False]]


def test_last_sixty_and_step_mismatch(trace):
    trace["obj"][2, 0, 2] = 0
    with pytest.raises(ValueError, match="step 3"):
        CHECK["measure"](trace)
    trace["success"][2] = False
    summary, _ = CHECK["measure"](trace)
    assert (summary["green_last60"], summary["blue_last60"], summary["red_last60"]) == (0, 1, 1)


def test_corrupt_archive_member_rejected_before_loading():
    with ZipFile(io.BytesIO(), "w") as archive:
        archive.writestr("run.npz", b"wrong run")
        with pytest.raises(ValueError, match="SHA-256 mismatch"):
            CHECK["verify"](archive, {"source": "run.npz", "sha256": "0" * 64})
