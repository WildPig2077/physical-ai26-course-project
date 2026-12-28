"""CPU-only T017 checks for sensor clocks, episode boundaries and LeRobot pairing."""
import numpy as np
import pytest

from scripts.diagnostics import toy_blocks_observation_timing_compare as probe


def sensors(hz):
    ticks = np.arange(probe.STEPS)[:, None] + np.arange(2)
    stride = 60 // hz
    frame = ticks // stride
    stamps = np.stack([frame + 1, ticks / 60, frame * stride / 60], axis=-1)
    stamps = np.tile(stamps[None, :, :, None], (probe.EPISODES, 1, 1, 2, 1))
    pose = np.zeros((*stamps.shape[:-1], 7))
    pose[..., 3] = 1
    pose[:, :, :, 1, 0] = frame * .001
    return stamps, pose


@pytest.mark.parametrize("hz", [30, 60])
def test_each_camera_has_its_own_update_and_pose(hz):
    stamps, pose = sensors(hz)
    source = probe.check_sensor(stamps, pose, hz)
    assert source[0, 5].tolist() == ([5, 5] if hz == 30 else [6, 6])
    stamps[2, 21, 0, 1, 2] -= 1 / 60
    with pytest.raises(ValueError, match="update"):
        probe.check_sensor(stamps, pose, hz)


def test_wrong_wrist_extrinsic_and_skipped_frame():
    stamps, pose = sensors(30)
    pose[:, :, :, 1, 0] = 0
    with pytest.raises(ValueError, match="Frozen wrist"):
        probe.check_sensor(stamps, pose, 30)
    stamps[0, 2, 0, 0, 0] = 1
    with pytest.raises(ValueError, match="counter"):
        probe.check_sensor(stamps, pose, 30)


def test_stale_rgb_despite_sensor_reset():
    rgb = np.zeros((3, 120, 2, 1, 1, 3), dtype=np.uint8)
    rgb[1, 2:] = 255
    rows = probe.residuals(rgb)
    assert rows[0]["previous_final_mae"] == 0
    assert rows[0]["current_step10_mae"] == 255
    assert rows[2]["current_step10_mae"] == 0
    assert rows[2]["previous_final_mae"] == 255


def test_fixed_motion_and_both_gripper_phases():
    a = probe.commands()
    assert a.shape == (3, 120, 8)
    np.testing.assert_allclose(a[..., 1], np.deg2rad(-26))
    assert np.all(a[:, :10, 0] == 0)
    assert np.all(np.diff(a[:, 9:30, 0]) > 0)
    np.testing.assert_allclose(a[:, 29:, 0], .24)
    assert np.flatnonzero(np.diff(a[0, :, 7])).tolist() == [59, 87]
    assert np.flatnonzero(np.diff(a[1, :, 7])).tolist() == [60, 88]


def test_buffer_rejects_cross_episode_shift_and_bad_camera():
    buf = [[j, i, dict(front=True, wrist=True)] for j in range(3) for i in range(6, 121)]
    probe.check_buffer(buf)
    buf[115][0] = 0
    with pytest.raises(ValueError, match="step mapping"):
        probe.check_buffer(buf)
    buf[115][0] = 1
    buf[115][2]["wrist"] = False
    with pytest.raises(ValueError, match="RGB"):
        probe.check_buffer(buf)


def test_parquet_uses_pre_state_but_post_object():
    trace = dict(q=np.zeros((3, 120, 3, 9)), obj=np.zeros((3, 120, 2, 4, 7)), a=probe.commands())
    trace["q"][:, :, 2] = 1
    trace["obj"][:, :, 1] = 2
    rows = []
    for j in range(3):
        for i in range(115):
            row = dict(episode_index=j, frame_index=i, timestamp=i / 60, index=len(rows),
                       action=trace["a"][j, i + 5])
            row["observation.state"] = [0.] * 9
            for name in probe.BLOCKS:
                row["object_position." + name] = [2.] * 3
            rows.append(row)
    probe.check_rows(rows, trace)
    rows[1]["object_position.green_block"] = [0.] * 3
    with pytest.raises(AssertionError, match="green_block"):
        probe.check_rows(rows, trace)


def test_identical_images_can_be_fresh_updates():
    from io import StringIO
    import csv

    a = probe.commands()
    stamps, pose = sensors(60)
    q = np.zeros((3, 120, 3, 9))
    q[:, :, :, :7] = a[:, :1, None, :7]
    objects = np.zeros((3, 120, 2, 4, 7))
    objects[:, 0, 0, 0, 0] = [3.15, 3.42, 3.15]
    force = np.zeros((3, 120, 1, 4, 3))
    force[0, 0, 0, 0, 1] = 19
    trace = dict(a=a, stamps=stamps, pose=pose, q=q, obj=objects, forces_N=force)
    rgb = np.broadcast_to(np.uint8(0), (3, 120, 2, 480, 640, 3))
    stream = StringIO()
    stats = probe.inspect_stream(dict(mode="demo", camera_hz=60, body_names=["link"]),
                                 trace, rgb, csv.writer(stream))
    assert stats["held_rows"] == {"front": 0, "wrist": 0}
    assert stats["nonzero_contact_steps"] == 1
    assert stats["first_step_peak_N"] == 19
    assert len(stream.getvalue().splitlines()) == 720
    objects[1, 10, 1, 3, 4] = np.nan
    with pytest.raises(ValueError, match="object poses"):
        probe.inspect_stream(dict(mode="demo", camera_hz=60, body_names=["link"]),
                             trace, rgb, csv.writer(stream))
