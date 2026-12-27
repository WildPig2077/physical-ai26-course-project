"""Offline T017 checks. No Kit, policy, network or simulator imports."""
import csv
import json

import numpy as np

if __package__:
    from .toy_blocks_observation_timing import BLOCKS, CAMS, EPISODES, SKIP, STEPS, commands
else:
    from toy_blocks_observation_timing import BLOCKS, CAMS, EPISODES, SKIP, STEPS, commands


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def read_json(path):
    return json.loads(path.read_text(encoding="utf8"))


def check_sensor(stamps, pose, hz):
    """Validate actual updates independently of RGB changes. Returns 1-based pre-action steps."""
    require(hz in (30, 60), "Unexpected camera rate")
    require(stamps.shape == (EPISODES, STEPS, 2, 2, 3), "Missing sensor timestamps")
    require(pose.shape == (EPISODES, STEPS, 2, 2, 7), "Missing camera transforms")
    require(np.isfinite(stamps).all() and np.isfinite(pose).all(), "Invalid sensor evidence")
    ticks = np.arange(STEPS)[:, None] + np.arange(2)
    frame, clock, update = np.moveaxis(stamps, -1, 0)
    stride = 60 // hz
    require(np.all(frame == (ticks // stride + 1)[..., None]), "Frame counter mismatch")
    # Single precision timestamps accumulated over two seconds.
    require(np.allclose(clock * 60, ticks[..., None], rtol=0, atol=.0001), "Sensor clock mismatch")
    require(np.allclose(update * 60, (ticks // stride * stride)[..., None], rtol=0, atol=.0001),
            "Sensor update mismatch")
    np.testing.assert_allclose(np.linalg.norm(pose[..., 3:], axis=-1), 1, atol=1e-5)
    np.testing.assert_array_equal(pose[:, 1:, 0], pose[:, :-1, 1])
    source = np.rint(update[:, :, 0] * 60).astype(int)
    for k in range(2):
        np.testing.assert_array_equal(pose[:, :, 0, k], pose[np.arange(EPISODES)[:, None], source[:, :, k], 0, k])
    require(np.all(np.ptp(pose[:, :, 0, 1, :3], axis=1).max(axis=1) > 1e-4), "Frozen wrist pose")
    return source + 1


def marker(rgb, k):
    """Centroids in pixels for this fixture only. Front green bridge and wrist blue block."""
    if k == 0:
        r, g, b = rgb[220:385, 170:435].astype(float).transpose(2, 0, 1)
        y, x = np.where((g > 1.45 * r) & (g > 1.45 * b) & (g > 80))
        x, y = x + 170, y + 220
    else:
        r, g, b = rgb.astype(float).transpose(2, 0, 1)
        y, x = np.where((b > 1.5 * r) & (b > 1.25 * g) & (b > 75))
    return [round(x.mean(), 2), round(y.mean(), 2)] if len(x) > 20 else None


def residuals(rgb):
    """Compare first views to the preceding final view and current stationary step 10.

    Descriptive raw errors only. The first sensor update after reset can still show
    the previous episode, so update timestamps alone cannot certify RGB freshness.
    """
    rows = []
    for j in range(1, EPISODES):
        for k, cam in enumerate(CAMS):
            previous = rgb[j - 1, -1, k]
            current = rgb[j, 9, k]
            for i in range(SKIP + 1):
                pixels = rgb[j, i, k].astype(np.int16)
                rows.append(dict(episode=j, camera=cam, step=i + 1,
                                 previous_final_mae=np.abs(pixels - previous).mean(),
                                 current_step10_mae=np.abs(pixels - current).mean()))
    return rows


def inspect_stream(meta, trace, rgb, writer):
    mode = meta["mode"]
    hz = meta["camera_hz"]
    source = check_sensor(trace["stamps"], trace["pose"], hz)
    q = trace["q"]
    require(q.shape == (EPISODES, STEPS, 3, 9) and np.isfinite(q).all(), "Invalid joint positions")
    require(trace["obj"].shape == (EPISODES, STEPS, 2, 4, 7)
            and np.isfinite(trace["obj"]).all(), "Invalid object poses")
    np.testing.assert_array_equal(trace["a"], commands())
    np.testing.assert_allclose(q[:, 0, 0, :7], trace["a"][:, 0, :7], atol=1e-5)
    forces = trace["forces_N"]
    require(forces.shape == (EPISODES, STEPS, len(meta["body_names"]), 4, 3)
            and np.isfinite(forces).all(), "Missing contact evidence")
    force_norm = np.linalg.norm(forces, axis=-1)
    np.testing.assert_array_equal(q[:, :, 0], q[:, :, 1])
    np.testing.assert_array_equal(q[:, 1:, 0], q[:, :-1, 2])
    np.testing.assert_allclose(trace["obj"][:, 0, 0, 0, 0], [3.15, 3.42, 3.15], atol=1e-5)
    require(rgb.shape == (EPISODES, STEPS, 2, 480, 640, 3) and rgb.dtype == np.uint8, "RGB format")
    reset = []
    repeated = dict.fromkeys(CAMS, 0)
    for j in range(EPISODES):
        for i in range(STEPS):
            for k, cam in enumerate(CAMS):
                frame, clock, stamp = trace["stamps"][j, i, 0, k]
                held = source[j, i, k] != i + 1
                if held:
                    require(np.array_equal(rgb[j, i, k], rgb[j, i - 1, k]), "Held RGB changed")
                    repeated[cam] += 1
                row = i - SKIP if mode == "demo" and i >= SKIP else ""
                writer.writerow([mode, j, i + 1, row, cam, int(frame), source[j, i, k], clock, stamp,
                                 *trace["pose"][j, i, 0, k]])
            if i <= SKIP or i == STEPS - 1:
                reset.append(dict(episode=j, step=i + 1, front_green=marker(rgb[j, i, 0], 0),
                                  wrist_blue=marker(rgb[j, i, 1], 1)))
    return dict(reset_px=reset, held_rows=repeated, reset_mae=residuals(rgb),
                first_step_peak_N=force_norm[:, 0].max(), max_net_N=force_norm[..., 0].max(),
                max_block_N=force_norm[..., 1:].max(),
                nonzero_contact_steps=int(np.count_nonzero(force_norm.any(axis=(2, 3)))))


def check_buffer(buf):
    expected = [(j, i + 1) for j in range(EPISODES) for i in range(SKIP, STEPS)]
    require([(j, i) for j, i, _ in buf] == expected, "Recorder step mapping mismatch")
    require(all(checks == dict.fromkeys(CAMS, True) for _, _, checks in buf), "Recorder RGB mismatch")


def check_rows(rows, trace):
    count = EPISODES * (STEPS - SKIP)
    require(len(rows) == count, "Parquet row count")
    for n, row in enumerate(rows):
        j, f = divmod(n, STEPS - SKIP)
        require((row["episode_index"], row["frame_index"], row["index"]) == (j, f, n)
                and abs(row["timestamp"] - f / 60) < 1e-5, f"Invalid row {n}")
    columns = {"observation.state": trace["q"][:, :, 1], "action": trace["a"]}
    for k, block in enumerate(BLOCKS):
        columns["object_position." + block] = trace["obj"][:, :, 1, k, :3]
    for name, arr in columns.items():
        np.testing.assert_array_equal([row[name] for row in rows], arr[:, SKIP:].reshape(count, -1),
                                      err_msg=name)


def readback(root, trace, rgb):
    import av
    import pyarrow.parquet as pq

    info = read_json(root / "meta/info.json")
    count = EPISODES * (STEPS - SKIP)
    require(info["codebase_version"].startswith("v3.") and info["fps"] == 60
            and info["total_frames"] == count and info["total_episodes"] == EPISODES, "LeRobot metadata")
    rows = [r for path in sorted((root / "data").rglob("*.parquet"))
            for r in pq.ParquetFile(path).read().to_pylist()]
    check_rows(rows, trace)
    result = {"rows": count}
    for k, cam in enumerate(CAMS):
        mae, first = [], []
        for path in sorted((root / "videos" / ("observation.images." + cam)).rglob("*.mp4")):
            with av.open(str(path)) as container:
                for frame in container.decode(video=0):
                    j, idx = divmod(len(mae), STEPS - SKIP)
                    require(j < EPISODES, "Extra video frame")
                    pixels = frame.to_ndarray(format="rgb24")
                    if idx == 0:
                        first.append(marker(pixels, k))
                    mae.append(np.abs(rgb[j, idx + SKIP, k].astype(np.int16) - pixels).mean())
        require(len(mae) == count, f"Incomplete {cam} video")
        result[cam] = dict(frames=len(mae), mean_mae=np.mean(mae), max_mae=max(mae), first_px=first)
    return result


def compare(out, requested_hz=None):
    folders = [out / mode for mode in ("demo", "roll")]
    meta = [read_json(folder / "meta.json") for folder in folders]
    hz = meta[0]["camera_hz"]
    require(requested_hz in (None, hz), "Wrong comparison rate")
    require([m["reset_renders"] for m in meta] == [0, 5], "Reset settings changed")
    for key in ("camera_hz", "dt", "seed", "initial_j2_deg", "body_names", "joint_names", "cams", "episodes", "simulator", "isaaclab"):
        require(meta[0][key] == meta[1][key], f"Different capture conditions: {key}")
    require(meta[0]["dt"] == 1 / 60 and all(meta[0]["cams"][c]["period"] == 1 / hz for c in CAMS),
            "Incorrect control or sensor period")
    result = dict(diagnostic_only=True, camera_hz=hz, steps_per_side=EPISODES * STEPS,
                  first_demo_step=SKIP + 1, first_roll_step=1)
    traces = []
    with (out / "steps.csv").open("w", newline="", encoding="utf8") as file:
        writer = csv.writer(file)
        writer.writerow(["mode", "episode_index", "step", "dataset_frame", "camera", "frame",
                         "update_step", "clock_s", "update_s", "x_m", "y_m", "z_m", "qw", "qx", "qy", "qz"])
        for folder, m in zip(folders, meta):
            require(m["mode"] == folder.name, "Wrong capture mode")
            with np.load(folder / "trace.npz") as data:
                trace = dict(data)
            traces.append(trace)
            rgb = np.load(folder / "rgb.npy", mmap_mode="r")
            result[folder.name] = inspect_stream(m, trace, rgb, writer)
            if folder.name == "demo":
                check_buffer(m["buf"])
                result["readback"] = readback(folder / m["dataset"], trace, rgb)
    # Compare the actual reset configuration before interpreting later motion.
    np.testing.assert_array_equal(traces[0]["obj"][:, 0, 0], traces[1]["obj"][:, 0, 0])
    np.testing.assert_array_equal(traces[0]["q"][:, 0, 0], traces[1]["q"][:, 0, 0])
    result["max_abs_difference"] = {key: np.max(np.abs(traces[0][key] - traces[1][key])).item()
                                    for key in ("q", "a", "stamps", "pose")}
    objects = np.abs(traces[0]["obj"] - traces[1]["obj"])
    result["max_abs_difference"].update(object_position_m=float(objects[..., :3].max()),
                                        object_quaternion_component=float(objects[..., 3:].max()))
    (out / "summary.json").write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf8")
    print("T017 diagnostic only. Review reset markers and video errors in", out / "summary.json")
