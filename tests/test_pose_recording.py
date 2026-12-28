"""Pose sidecars retain source states across held frames, resets and parallel environments."""
import json
from types import SimpleNamespace

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import torch

from simulator.utils.pose_recording import CAMERAS, OBJECTS, PoseRecording, validate_poses


class Scene(dict):
    pass


def environment():
    scene = Scene()
    scene.env_origins = torch.tensor([[0., 0., 0.], [15., -7.5, 0.]])
    for i, name in enumerate(OBJECTS):
        state = torch.zeros((2, 13))
        state[:, :3] = scene.env_origins + torch.tensor([i * .1, .8, .4])
        state[:, 3] = 1
        scene[name] = SimpleNamespace(data=SimpleNamespace(root_state_w=state))
    for name in CAMERAS:
        scene[name] = SimpleNamespace(frame=torch.ones(2, dtype=torch.int64), _timestamp=torch.zeros(2),
            _timestamp_last_update=torch.zeros(2), _data=SimpleNamespace(pos_w=scene.env_origins.clone(),
            quat_w_ros=torch.tensor([[1., 0., 0., 0.]] * 2),
            intrinsic_matrices=torch.eye(3).repeat(2, 1, 1), output={"rgb": torch.zeros((2, 4, 4, 3), dtype=torch.uint8)}))
    env = SimpleNamespace(scene=scene, num_envs=2, step_dt=1/60, cfg=SimpleNamespace(decimation=1),
                          obs_buf={"policy": {name: scene[name]._data.output["rgb"].clone() for name in CAMERAS}})
    return env


@pytest.fixture
def capture(tmp_path):
    root = tmp_path / "dataset"
    root.mkdir()
    env = environment()
    writer = PoseRecording(tmp_path / "poses", env, SimpleNamespace(root=root, repo_id="local/test"), 1)
    dataset_rows = []
    for episode in range(2):
        for i, name in enumerate(OBJECTS):
            env.scene[name].data.root_state_w[:, 0] = env.scene.env_origins[:, 0] + i * .1 + episode
        for name in CAMERAS:
            sensor = env.scene[name]
            sensor.frame[:] = 1
            sensor._timestamp[:] = sensor._timestamp_last_update[:] = 0
            sensor._data.output["rgb"][:] = episode * 50
            env.obs_buf["policy"][name] = sensor._data.output["rgb"].clone()
        writer.reset([0, 1])
        for step in range(1, 5):
            writer.pre_step()
            images = {name: env.obs_buf["policy"][name].clone() for name in CAMERAS}
            for name in OBJECTS:
                env.scene[name].data.root_state_w[:, 0] += .001
                # Include changing object orientation, including the storage box.
                angle = torch.tensor(step * .01)
                env.scene[name].data.root_state_w[:, 3] = torch.cos(angle / 2)
                env.scene[name].data.root_state_w[:, 6] = torch.sin(angle / 2)
            for env_id in range(2):
                frame = {f"observation.images.{name}": images[name][env_id].numpy() for name in CAMERAS}
                writer.post_step(env_id, step - 2 if step > 1 else None, frame if step > 1 else None)
                if step > 1:
                    dataset_rows.append(dict(episode_index=episode * 2 + env_id, frame_index=step - 2,
                        timestamp=(step - 2)/60, **{f"object_position.{name}":
                        (env.scene[name].data.root_state_w[env_id, :3] - env.scene.env_origins[env_id]).tolist() for name in OBJECTS[:3]}))
            for name in CAMERAS:
                sensor = env.scene[name]
                sensor._timestamp[:] = step / 60
                # Front 30 Hz, wrist 60 Hz; held RGB and extrinsics remain at their source time.
                if name == "wrist" or step % 2 == 0:
                    sensor.frame += 1
                    sensor._timestamp_last_update[:] = step / 60
                    sensor._data.output["rgb"][:] = episode * 50 + step
                    sensor._data.pos_w[:, 0] = env.scene.env_origins[:, 0] + step * .01
                env.obs_buf["policy"][name] = sensor._data.output["rgb"].clone()
        for env_id in range(2):
            writer.export(env_id, "written", episode * 2 + env_id)
    writer.close()
    (root / "meta").mkdir()
    (root / "meta/info.json").write_text('{}')
    (root / "data/chunk-000").mkdir(parents=True)
    dataset_rows.sort(key=lambda row: (row["episode_index"], row["frame_index"]))
    pq.write_table(pa.Table.from_pylist(dataset_rows), root / "data/chunk-000/file-000.parquet")
    return tmp_path / "poses", root


def test_full_poses_and_camera_source_steps_survive_resets(capture):
    poses, _ = capture
    report = validate_poses(poses)
    assert report["issues"] == []
    assert report["control_steps"] == 16
    assert report["saved_episodes"] == 4 and report["saved_frames_checked"] == 12
    rows = [json.loads(line) for line in (poses / "poses.jsonl").read_text().splitlines()]
    step2 = next(r for r in rows if r["kind"] == "step" and r["step"] == 2)
    assert step2["cameras"]["front"]["source_step"] == 0
    assert step2["cameras"]["wrist"]["source_step"] == 1
    assert step2["post_objects"]["storage_box"][0] != step2["pre_objects"]["storage_box"][0]
    assert step2["post_objects"]["storage_box"][6] != 0
    # The second environment's origin is removed exactly once.
    other = next(r for r in rows if r["kind"] == "reset" and r["env_id"] == 1)
    np.testing.assert_allclose(other["objects"]["storage_box"][:3], [.3, .8, .4], atol=1e-6)


@pytest.mark.parametrize("change", ["future", "wrong_source_pose", "timestamp", "missing_step", "quaternion", "saved_rgb", "cross_episode", "nan_clock"])
def test_detects_temporal_and_pose_corruption(capture, change):
    poses, _ = capture
    path = poses / "poses.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    target = next(r for r in rows if r["kind"] == "step" and r["step"] == 3 and r["env_id"] == 0)
    if change == "future":
        target["cameras"]["front"]["source_step"] = 99
    elif change == "wrong_source_pose":
        target["cameras"]["front"]["source_objects"]["storage_box"][0] += .1
    elif change == "timestamp":
        target["cameras"]["wrist"]["sensor_time_s"] += 1/60
    elif change == "missing_step":
        rows.remove(target)
    elif change == "quaternion":
        target["post_objects"]["storage_box"][3:] = [0, 0, 0, 0]
    elif change == "saved_rgb":
        target["saved_rgb_matches"]["wrist"] = False
    elif change == "nan_clock":
        target["cameras"]["wrist"]["sensor_time_s"] = float("nan")
    else:
        target["capture_episode"] = 27
    path.write_text(''.join(json.dumps(r)+'\n' for r in rows))
    with pytest.raises((ValueError, KeyError)):
        validate_poses(poses)


def test_dataset_position_must_match_post_step_pose(capture):
    poses, root = capture
    path = root / "data/chunk-000/file-000.parquet"
    rows = pq.read_table(path).to_pylist()
    rows[0]["object_position.green_block"][0] += .01
    pq.write_table(pa.Table.from_pylist(rows), path)
    with pytest.raises(ValueError, match="XYZ differs"):
        validate_poses(poses)


def test_existing_pose_capture_is_never_overwritten(capture):
    poses, root = capture
    original = (poses / "manifest.json").read_bytes()
    with pytest.raises(FileExistsError):
        PoseRecording(poses, environment(), SimpleNamespace(root=root, repo_id="local/test"), 1)
    assert (poses / "manifest.json").read_bytes() == original


def test_pose_directory_must_be_dataset_external(tmp_path):
    with pytest.raises(ValueError, match="outside"):
        PoseRecording(tmp_path / "dataset/poses", environment(), SimpleNamespace(root=tmp_path / "dataset", repo_id="local/test"), 5)


def test_unfinished_capture_is_not_success(tmp_path):
    env = environment()
    writer = PoseRecording(tmp_path / "poses", env, SimpleNamespace(root=tmp_path / "dataset", repo_id="local/test"), 5)
    writer.reset([0, 1])
    writer.pre_step()
    writer.post_step(0, None)
    writer.post_step(1, None)
    writer.close()
    report = validate_poses(tmp_path / "poses")
    assert report["status"] == "failed" and len(report["issues"]) == 2


def test_moved_dataset_uses_explicit_override(capture, tmp_path):
    poses, root = capture
    relocated = tmp_path / "relocated"
    root.rename(relocated)
    with pytest.raises(FileNotFoundError, match="--dataset"):
        validate_poses(poses)
    assert validate_poses(poses, relocated)["saved_frames_checked"] == 12


def test_missing_finalize_is_rejected(capture):
    poses, _ = capture
    path = poses / "poses.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    rows = [row for row in rows if not (row["kind"] == "export" and row["capture_episode"] == 1)]
    path.write_text(''.join(json.dumps(row)+'\n' for row in rows))
    assert validate_poses(poses)["status"] == "failed"


def test_first_five_steps_are_retained_without_dataset_frames(tmp_path):
    env = environment()
    writer = PoseRecording(tmp_path / "poses", env, SimpleNamespace(root=tmp_path / "dataset", repo_id="local/test"), 5)
    writer.reset([0, 1])
    for step in range(1, 6):
        for name in CAMERAS:
            env.scene[name]._timestamp[:] = (step - 1) / 60
        writer.pre_step()
        for env_id in range(2):
            writer.post_step(env_id, None)
    for env_id in range(2):
        writer.export(env_id, "discarded", None)
    writer.close()
    report = validate_poses(tmp_path / "poses")
    assert report["control_steps"] == 10 and report["saved_frames_checked"] == 0
    assert report["issues"] == []
