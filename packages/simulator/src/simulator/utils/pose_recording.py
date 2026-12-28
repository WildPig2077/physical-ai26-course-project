"""Opt-in, dataset-external Toy Blocks poses and camera source-time records.

Root poses use environment-local metres and wxyz quaternions. Camera clocks
identify sensor updates, not proof that rendered content has settled after reset.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from math import isclose, isfinite
from pathlib import Path

OBJECTS = ("green_block", "blue_block", "red_block", "storage_box")
CAMERAS = ("front", "wrist")


def values(value):
    if hasattr(value, "detach"):
        value = value.detach().cpu().numpy()
    return value.tolist()


def snapshot(env, env_id):
    origin = env.scene.env_origins[env_id]
    result = {}
    for name in OBJECTS:
        pose = env.scene[name].data.root_state_w[env_id, :7].clone()
        pose[:3] -= origin
        result[name] = values(pose)
    return result


def rgb_hash(rgb):
    if hasattr(rgb, "detach"):
        rgb = rgb.detach().cpu().numpy()
    return hashlib.sha256(rgb[..., :3].tobytes()).hexdigest()


class PoseRecording:
    def __init__(self, directory, env, dataset, skip_frames):
        self.directory = Path(directory).resolve()
        root = Path(dataset.root).resolve()
        if self.directory.is_relative_to(root) or root.is_relative_to(self.directory):
            raise ValueError("Pose records must be outside the LeRobot dataset")
        if env.cfg.decimation != 1:
            raise ValueError("Pose capture currently requires decimation=1 for camera-to-physics matching")
        self.directory.mkdir(parents=True, exist_ok=True)
        self.manifest = dict(schema="toy-blocks-poses/v1", dataset_ref=str(root),
            repo_id=dataset.repo_id, simulator_source=str(Path(__file__).resolve()), step_dt_s=env.step_dt, sensor_clock_tolerance_s=env.step_dt / 10, skip_frames=int(skip_frames),
            objects=list(OBJECTS), cameras=list(CAMERAS), coordinates="environment-local", quaternion="wxyz",
            camera_axes="ROS: right/down/forward", capture_id=self.directory.name, capture_directory=str(self.directory),
            camera_content_alignment="unverified; validate reset content separately under T017")
        # Existing manifests are never overwritten, even when a previous run crashed.
        with (self.directory / "manifest.json").open("x", encoding="utf-8") as stream:
            json.dump(self.manifest, stream, indent=2)
        self.stream = (self.directory / "poses.jsonl").open("x", encoding="utf-8")
        self.env = env
        self.episodes = {}
        self.serials = {}
        self.closed = False

    def emit(self, row):
        self.stream.write(json.dumps(row, allow_nan=False) + "\n")
        self.stream.flush()

    def reset(self, env_ids):
        for env_id in env_ids:
            env_id = int(env_id)
            old = self.episodes.get(env_id)
            if old is not None and not old.get("exported"):
                self.export(env_id, "unexported", None)
            serial = self.serials.get(env_id, -1) + 1
            self.serials[env_id] = serial
            poses = snapshot(self.env, env_id)
            self.episodes[env_id] = dict(serial=serial, step=0, history={0: poses}, cameras={}, pending=None)
            self.emit(dict(kind="reset", env_id=env_id, capture_episode=serial, step=0, time_s=0.,
                           env_origin=values(self.env.scene.env_origins[env_id]), objects=poses))

    def pre_step(self):
        for env_id in range(self.env.num_envs):
            if env_id not in self.episodes:
                raise RuntimeError("Pose logging needs env.reset() before stepping")
            ep = self.episodes[env_id]
            if ep.get("exported"):
                raise RuntimeError("Reset before stepping an exported pose episode")
            step = ep["step"] + 1
            pre = snapshot(self.env, env_id)
            cameras = {}
            for name in CAMERAS:
                sensor = self.env.scene[name]
                # Read existing buffers. Accessing sensor.data here would trigger an extra update.
                frame = int(sensor.frame[env_id].item())
                stamp = float(sensor._timestamp_last_update[env_id].item())
                clock = float(sensor._timestamp[env_id].item())
                identity = (frame, stamp)
                previous = ep["cameras"].get(name)
                if previous is None or previous[0] != identity:
                    source = round(stamp / self.env.step_dt)
                    aligned = isclose(stamp, source * self.env.step_dt, abs_tol=self.env.step_dt / 10, rel_tol=0)
                    objects = ep["history"].get(source) if aligned else None
                    pos = sensor._data.pos_w[env_id] - self.env.scene.env_origins[env_id]
                    camera = dict(frame_id=frame, sensor_time_s=stamp, source_step=source if objects else None,
                        source_objects=deepcopy(objects), pos=values(pos), quat=values(sensor._data.quat_w_ros[env_id]),
                        K=values(sensor._data.intrinsic_matrices[env_id]),
                        rgb_sha256=rgb_hash(sensor._data.output["rgb"][env_id]),
                        alignment="sensor_clock_only" if objects else "missing_source_state")
                    ep["cameras"][name] = identity, camera
                camera = deepcopy(ep["cameras"][name][1])
                camera["sensor_clock_s"] = clock
                camera["rgb_matches_observation"] = camera["rgb_sha256"] == rgb_hash(self.env.obs_buf["policy"][name][env_id])
                cameras[name] = camera
            ep["pending"] = dict(kind="step", env_id=env_id, capture_episode=ep["serial"], step=step,
                pre_time_s=(step - 1) * self.env.step_dt, post_time_s=step * self.env.step_dt,
                pre_objects=pre, cameras=cameras)

    def post_step(self, env_id, frame_index, frame=None, attempt_key=None):
        ep = self.episodes[env_id]
        row = ep["pending"]
        if row is None:
            raise RuntimeError("Missing pre-step pose snapshot")
        row["post_objects"] = snapshot(self.env, env_id)
        row["frame_index"] = frame_index
        row["attempt_key"] = attempt_key
        if frame is not None:
            row["saved_rgb_matches"] = {name: rgb_hash(frame[f"observation.images.{name}"]) ==
                row["cameras"][name]["rgb_sha256"] for name in CAMERAS}
        ep["step"] = row["step"]
        ep["history"][row["step"]] = row["post_objects"]
        self.emit(row)
        ep["pending"] = None

    def export(self, env_id, status, index):
        ep = self.episodes.get(env_id)
        if ep is None or ep.get("exported"):
            return
        self.emit(dict(kind="export", env_id=env_id, capture_episode=ep["serial"], step=ep["step"],
                       status=status, saved_episode_index=index))
        ep["exported"] = True

    def close(self):
        if self.closed:
            return
        try:
            for env_id in self.episodes:
                self.export(env_id, "unexported", None)
        finally:
            self.stream.close()
            self.closed = True


def validate_poses(directory, dataset_override=None):
    """Validate structure and source-time mapping; cross-check saved rows without a simulator."""
    import numpy as np
    import pyarrow.parquet as pq

    directory = Path(directory)
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    if manifest["schema"] != "toy-blocks-poses/v1":
        raise ValueError("Unsupported pose schema")
    dt, skip = manifest["step_dt_s"], manifest["skip_frames"]
    if not isfinite(dt) or dt <= 0 or type(skip) is not int or skip < 0:
        raise ValueError("Invalid pose time base")
    tolerance = dt / 10
    states, exports, issues = {}, {}, []
    total_steps = 0

    def check_objects(objects, label):
        if not isinstance(objects, dict) or set(objects) != set(OBJECTS):
            raise ValueError(f"{label}: missing object poses")
        for name, pose in objects.items():
            a = np.asarray(pose, dtype=float)
            if a.shape != (7,) or not np.isfinite(a).all() or abs(np.linalg.norm(a[3:]) - 1) > 1e-3:
                raise ValueError(f"{label}/{name}: invalid xyz+wxyz pose")

    def same_objects(a, b):
        return all(np.allclose(a[name], b[name], atol=1e-6, rtol=0) for name in OBJECTS)

    with (directory / "poses.jsonl").open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            row = json.loads(line)
            key = row["env_id"], row["capture_episode"]
            label = f"line {line_number}, env/episode {key}"
            if any(type(i) is not int or i < 0 for i in key):
                raise ValueError(f"{label}: invalid identity")
            if row["kind"] == "reset":
                if key in states:
                    raise ValueError(f"{label}: duplicate reset")
                check_objects(row["objects"], label)
                if row["step"] != 0 or row["time_s"] != 0:
                    raise ValueError(f"{label}: invalid reset time")
                states[key] = dict(step=0, history={0: row["objects"]}, cameras={}, rows={})
                continue
            if key not in states or key in exports:
                raise ValueError(f"{label}: missing reset or data after export")
            ep = states[key]
            if row["kind"] == "export":
                if row["step"] != ep["step"]:
                    raise ValueError(f"{label}: export step mismatch")
                status, index = row["status"], row["saved_episode_index"]
                if status not in {"written", "discarded", "no_frames", "unexported", "write_failed", "unconfirmed"}:
                    raise ValueError(f"{label}: invalid export status")
                if (status == "written") != (type(index) is int and index >= 0):
                    raise ValueError(f"{label}: invalid saved episode mapping")
                if status in {"write_failed", "unconfirmed"} or (status == "unexported" and ep["step"]):
                    issues.append(f"{label}: {status} trajectory")
                exports[key] = row
                continue
            if row["kind"] != "step" or row["step"] != ep["step"] + 1:
                raise ValueError(f"{label}: missing or unordered control step")
            step = row["step"]
            for name, expected in (("pre_time_s", (step - 1) * dt), ("post_time_s", step * dt)):
                if not isfinite(row[name]) or abs(row[name] - expected) > 1e-8:
                    raise ValueError(f"{label}: {name} mismatch")
            for name in ("pre_objects", "post_objects"):
                check_objects(row[name], label + "/" + name)
            if set(row["cameras"]) != set(CAMERAS):
                raise ValueError(f"{label}: missing camera")
            for name, camera in row["cameras"].items():
                source = camera["source_step"]
                if type(source) is not int or not 0 <= source <= step - 1:
                    raise ValueError(f"{label}/{name}: camera source missing or from the future")
                if not isfinite(camera["sensor_time_s"]) or abs(camera["sensor_time_s"] - source * dt) > tolerance:
                    raise ValueError(f"{label}/{name}: wrong capture timestamp")
                if not isfinite(camera["sensor_clock_s"]) or abs(camera["sensor_clock_s"] - (step - 1) * dt) > tolerance:
                    raise ValueError(f"{label}/{name}: wrong sensor clock")
                check_objects(camera["source_objects"], label + "/" + name)
                reference = ep["history"][source]
                if not same_objects(camera["source_objects"], reference):
                    raise ValueError(f"{label}/{name}: capture poses do not match source step")
                for field, shape in (("K", (3, 3)), ("pos", (3,)), ("quat", (4,))):
                    a = np.asarray(camera[field], dtype=float)
                    if a.shape != shape or not np.isfinite(a).all():
                        raise ValueError(f"{label}/{name}: invalid camera {field}")
                if abs(np.linalg.norm(camera["quat"]) - 1) > 1e-3 or camera["K"][0][0] <= 0 or camera["K"][1][1] <= 0:
                    raise ValueError(f"{label}/{name}: invalid camera calibration")
                if camera["rgb_matches_observation"] is not True:
                    raise ValueError(f"{label}/{name}: RGB observation differs from sensor buffer")
                previous = ep["cameras"].get(name)
                if previous is not None:
                    if camera["frame_id"] < previous["frame_id"] or source < previous["source_step"]:
                        raise ValueError(f"{label}/{name}: camera moved backwards")
                    if camera["frame_id"] == previous["frame_id"]:
                        for field in ("source_step", "sensor_time_s", "pos", "quat", "K", "rgb_sha256", "source_objects"):
                            if camera[field] != previous[field]:
                                raise ValueError(f"{label}/{name}: held camera frame changed {field}")
                ep["cameras"][name] = camera
            expected_frame = step - skip - 1 if step > skip else None
            if row["frame_index"] != expected_frame:
                raise ValueError(f"{label}: wrong dataset frame mapping")
            if expected_frame is not None:
                if row.get("saved_rgb_matches") != {name: True for name in CAMERAS}:
                    raise ValueError(f"{label}: saved RGB differs from captured observation")
                ep["rows"][expected_frame] = row
            attempt = row.get("attempt_key")
            if attempt is not None and attempt.get("env_id") != key[0]:
                raise ValueError(f"{label}: attempt belongs to another environment")
            if attempt is not None:
                if not isinstance(attempt.get("run_id"), str) or not attempt["run_id"] or type(attempt.get("round_id")) is not int or attempt["round_id"] < 0:
                    raise ValueError(f"{label}: invalid attempt identity")
                if "attempt" in ep and ep["attempt"] != attempt:
                    raise ValueError(f"{label}: attempt changed within capture episode")
                ep["attempt"] = attempt
            ep["step"] = step
            ep["history"][step] = row["post_objects"]
            total_steps += 1
    if not total_steps:
        issues.append("No control steps recorded")
    for key in states.keys() - exports.keys():
        issues.append(f"env/episode {key}: missing export/finalize record")
    saved = {}
    for key, event in exports.items():
        if event["status"] == "written":
            index = event["saved_episode_index"]
            if index in saved or not states[key]["rows"]:
                raise ValueError("Duplicate or empty saved episode mapping")
            saved[index] = states[key]["rows"]
    checked = 0
    if saved:
        root = Path(dataset_override or manifest["dataset_ref"])
        if not (root / "meta/info.json").is_file():
            raise FileNotFoundError(f"Dataset unavailable: {root}; use --dataset after relocation")
        seen = set()
        columns = ["episode_index", "frame_index", "timestamp", *[f"object_position.{n}" for n in OBJECTS[:3]]]
        for path in sorted((root / "data").glob("chunk-*/*.parquet")):
            for batch in pq.ParquetFile(path).iter_batches(columns=columns):
                for row in batch.to_pylist():
                    index = row["episode_index"]
                    if index not in saved:
                        continue
                    frame = row["frame_index"]
                    identity = index, frame
                    if identity in seen or frame not in saved[index]:
                        raise ValueError(f"Dataset {identity}: duplicate or unexpected frame")
                    seen.add(identity)
                    source = saved[index][frame]
                    if not isfinite(row["timestamp"]) or abs(row["timestamp"] - frame * dt) > 1e-5:
                        raise ValueError(f"Dataset {identity}: timestamp differs from control step")
                    for name in OBJECTS[:3]:
                        if not np.allclose(row[f"object_position.{name}"], source["post_objects"][name][:3], atol=1e-6, rtol=0):
                            raise ValueError(f"Dataset {identity}/{name}: XYZ differs from post-step pose")
                    checked += 1
        expected = {(index, frame) for index, rows in saved.items() for frame in rows}
        if seen != expected:
            raise ValueError("Dataset is missing pose-linked saved frames")
    return dict(schema=manifest["schema"], control_steps=total_steps, saved_episodes=len(saved),
                saved_frames_checked=checked, issues=issues, status="failed" if issues else "structural_alignment_passed",
                not_verified=["rendered content after reset", "projection accuracy", "contact labels", "quality and replay", "logging performance and physics invariance"])
