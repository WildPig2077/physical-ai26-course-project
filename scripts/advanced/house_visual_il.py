"""House Assembly visual imitation, from 640x480 front RGB to absolute Franka joint targets.

The student observes the first RGB frame and its own starting joints. All later
commands are open-loop. The arm has redundant joints, so we learn their motion
in hand space and decode it on one continuous branch of the 7-DoF arm. Neither
the simulator nor object pose labels are used for prediction. Inference needs
only NumPy. Training also needs PyArrow and PyAV to read the demonstrations.
Use --version 1 for direct decoding (default), 2 for smoothing between events,
3 for a gentler approach, or 4 to also raise the grasp by 5 mm.
Loading a model selects the matching decoder from the archive, regardless of name.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


def features(rgb):
    """Soft red and green chroma, returned as green (u,v), red (u,v) in pixels."""
    if rgb.shape != (480, 640, 3) or rgb.dtype != np.uint8:
        raise ValueError("Expected uint8 front RGB with shape (480,640,3)")
    crop = rgb[216:412, 72:576].astype(np.float32)
    r, g, b = crop.transpose(2, 0, 1)
    strengths = (
        ((g - np.maximum(r, b)) / np.maximum(g, 50), .12, .65),
        (np.minimum(np.minimum(r - g, r - b), r - 2*g + b) / np.maximum(r, 50), .085, .30),
    )
    keep = crop.max(axis=2) >= 55
    uv = []
    for a, lo, hi in strengths:
        weights = np.clip((a-lo)/(hi-lo), 0, 1)
        y, x = np.nonzero((weights > .15) & keep)
        if x.size < 55:
            raise ValueError("Both the green bridge and red roof must be visible at reset")
        # Bound the influence of isolated compression or reflection artifacts.
        valid = (abs(x - np.median(x)) < 31) & (abs(y - np.median(y)) < 22)
        w = weights[y, x].astype(float) * valid
        if w.sum() < 40:
            raise ValueError("Insufficient color support at reset")
        uv.append([72 + x @ w/w.sum(), 216 + y @ w/w.sum()])
    return np.array(uv)


# Franka link origins, in each preceding joint's coordinates (metres).
_LINKS = ((0, 0, .333), (0, 0, 0), (0, -.316, 0), (.0825, 0, 0),
          (-.0825, .384, 0), (0, 0, 0), (.088, 0, 0))
_TWIST = (0, -1, 1, 1, -1, 1, 1)  # quarter turns around local X
_LOW = np.array([-2.8973, -1.7628, -2.8973, -3.0718, -2.8973, -.0175, -2.8973])
_HIGH = np.array([2.8973, 1.7628, 2.8973, -.0698, 2.8973, 3.7525, 2.8973])


def forward(q, *, jacobian=False):
    """Batched link-seven frame at the hand origin, expressed in the robot base.

    Keeping a fixed tool yaw convention in both encoder and decoder cancels the
    constant flange-to-hand rotation. The hand is 107 mm along link seven Z.
    """
    shape = q.shape[:-1]
    flat = np.asarray(q, dtype=float).reshape(-1, 7)
    p = np.zeros((len(flat), 3))
    R = np.broadcast_to(np.eye(3), (len(flat), 3, 3))
    origins, axes = [], []
    for i, (xyz, s) in enumerate(zip(_LINKS, _TWIST)):
        p = p + R @ np.asarray(xyz)
        if s:
            R = R @ np.array([[1, 0, 0], [0, 0, -s], [0, s, 0]])
        if jacobian:
            origins.append(p)
            axes.append(R[:, :, 2])
        c, d = np.cos(flat[:, i]), np.sin(flat[:, i])
        x, y, z = R.transpose(2, 0, 1)
        R = np.stack([x*c[:, None] + y*d[:, None], y*c[:, None] - x*d[:, None], z], axis=2)
    p = p + .107*R[:, :, 2]
    result = (p.reshape(*shape, 3), R.reshape(*shape, 3, 3))
    if not jacobian:
        return result
    axes = np.stack(axes, axis=1)
    linear = np.cross(axes, p[:, None, :] - np.stack(origins, axis=1))
    J = np.concatenate([linear, axes], axis=2).transpose(0, 2, 1)
    return (*result, J.reshape(*shape, 6, 7))


def decode(q_reference, positions, rotations):
    """Damped least-squares projection of the regressed commands onto one arm branch."""
    q = q_reference.copy()
    for _ in range(8):
        p, R, J = forward(q, jacobian=True)
        dp = positions-p
        dr = .5*np.cross(R.swapaxes(1, 2), rotations.swapaxes(1, 2)).sum(axis=1)
        residual = np.concatenate([dp, dr], axis=1)
        if np.max(np.abs(residual)) < 2e-7:
            break
        JT = J.swapaxes(1, 2)
        solved = np.linalg.solve(J @ JT + .0001*np.eye(6), residual[..., None])
        q = np.clip(q + (JT @ solved)[..., 0], _LOW, _HIGH)
    return q


def image_fit(uv, xy):
    """Estimate a projective map to demonstrated horizontal hand targets.

    With an unrolled front camera the vertical pixel determines reach. A
    shared perspective denominator ties the two horizontal axes together.
    Fit the two silhouettes separately because their centroids differ.
    """
    u, v = (uv - [320., 310.]).T
    A = np.zeros((len(uv), 2, 5))
    A[:, 0, 0] = 1
    A[:, 0, 1] = v
    A[:, 1, 2] = 1
    A[:, 1, 3] = u
    A[:, :, 4] = -v[:, None]*xy
    beta, _, rank, _ = np.linalg.lstsq(A.reshape(-1, 5), xy.ravel(), rcond=None)
    if rank != 5:
        raise ValueError("The demonstrations do not span the image plane")
    return beta


def map_pixels(uv, beta):
    u, v = np.moveaxis(uv - [320., 310.], -1, 0)
    a, b, c, d, e = beta.T
    return np.stack([a+b*v, c+d*u], axis=-1) / (1+e*v)[..., None]


def fit(uv, actions, *, version=1):
    """Learn per-step position dependence, arm reference and gripper votes."""
    if type(version) is not int or version not in (1, 2, 3, 4):
        raise ValueError("Unsupported model version")
    if (actions.ndim != 3 or actions.shape[2] != 8 or uv.shape != (len(actions), 2, 2)
            or not np.isfinite(uv).all() or not np.isfinite(actions).all()):
        raise ValueError("Expected finite UV[N,2,2] and actions[N,T,8]")
    grip = np.sign(actions[:, :, 7].sum(axis=0))
    switch, = np.where(np.diff(grip) != 0)
    if len(switch) != 2 or switch[0] < 1 or not np.all(grip[switch+1] == [-1, 1]) or np.any(grip == 0):
        raise ValueError("Expected one unambiguous close and release per trajectory")
    events = switch + 1
    if version >= 3 and events[0] < 3:
        raise ValueError("Versions 3 and 4 need an interior sample on the approach")
    if version == 4 and events[1] >= len(grip)-1:
        raise ValueError("Version 4 needs a retreat after release")
    arm = actions[:, :, :7]
    p, R = forward(arm)
    # Features are ordered green, red. The corresponding labels are release, close.
    xy = p[:, events[::-1], :2]
    beta = np.stack([image_fit(uv[:, c], xy[:, c]) for c in range(2)])
    xy0 = xy.mean(axis=0)
    mean_p = p.mean(axis=0)
    # Fit one scalar gain per object per step, shared across the two base axes.
    basis = (xy-xy0).transpose(0, 2, 1).reshape(-1, 2)
    target = (p-mean_p)[:, :, :2].transpose(0, 2, 1).reshape(len(basis), -1)
    gains = np.linalg.lstsq(basis, target, rcond=None)[0].T
    left, _, right = np.linalg.svd(R.mean(axis=0))
    mean_R = left @ right
    if np.any(np.linalg.det(mean_R) < 0):
        raise ValueError("The average demonstration orientation is ambiguous")
    mode = dict(version=np.array(version))
    if version >= 2:
        mode["sigma"] = np.array(4)
    model = dict(**mode, beta=beta, xy0=xy0, mean_p=mean_p,
                mean_R=mean_R, reference=arm.mean(axis=0), gains=gains,
                grip=grip, events=events, startup_end=np.array(events[0]//2))
    if version == 4:
        model["grasp_raise_m"] = np.array(.005)
    return model


def _smooth_commands(q, events, sigma):
    """Only smooth arm targets away from startup, closing and releasing.

    A symmetric kernel is possible because the student decodes its entire
    trajectory up front. Preserve the original phase timing and grip signs.
    """
    radius = 4*sigma
    t = np.arange(-radius, radius+1, dtype=float)
    kernel = np.exp(-.5*(t/sigma)**2)
    kernel /= kernel.sum()
    padded = np.pad(q, ((radius, radius), (0, 0)), mode="edge")
    filtered = np.stack([np.convolve(column, kernel, mode="valid") for column in padded.T], axis=1)
    index = np.arange(len(q))[:, None]
    distance = np.abs(index-events).min(axis=1, keepdims=True)
    t = np.clip(np.minimum((index-18)/22, (distance-8)/14), 0, 1)
    weight = t**3*(10-15*t+6*t**2)
    return q + weight*(filtered-q)


def height_offset(model):
    """Fixed shift during grasp. Quintic ramps, zero endpoint velocity/acceleration."""
    n = int(model["startup_end"])
    close, release = model["events"]
    index = np.arange(len(model["grip"]), dtype=float)
    t = np.clip(np.minimum((index-n)/(close-n), (index[-1]-index)/(index[-1]-release)), 0., 1.)
    return float(model["grasp_raise_m"])*t**3*(10 - 15*t + 6*t**2)


def trajectory(uv, q0, model):
    """Decode a prediction once. Do not reuse the historical start poses."""
    version = model_version(model)
    knots = map_pixels(uv, model["beta"])
    target = model["mean_p"].copy()
    target[:, :2] += model["gains"] @ (knots-model["xy0"])
    # Replace the initial wall-affected part of the historical demonstrations
    # with a smooth approach from the *measured* starting configuration.
    n = int(model["startup_end"])
    q = model["reference"].copy()
    q[n:] = decode(q[n:], target[n:], model["mean_R"][n:])
    t = (np.arange(1, n+1)/(n+1))[:, None]
    blend = t**3*(10-15*t+6*t**2)
    q[:n] = q0[:7] + blend*(q[n]-q0[:7])
    if version == 2:
        q = _smooth_commands(q, model["events"], int(model["sigma"]))
    elif version >= 3:
        # The approach is a quintic interpolation of demonstrated hand Z.
        # Build the v3 reference with the exact v2 suffix, including
        # the effect of smoothing across the original close transition.
        h = int(model["events"][0])
        sigma = int(model["sigma"])
        original = _smooth_commands(q, model["events"], sigma)
        t = np.linspace(0., 1., h-n+1)[1:-1]
        phase = t**3*(10 - 15*t + 6*t**2)
        target[n+1:h, 2] = target[n, 2] + phase*(target[h, 2]-target[n, 2])
        q[n+1:h] = decode(model["reference"][n+1:h], target[n+1:h], model["mean_R"][n+1:h])
        q = _smooth_commands(q, model["events"], sigma)
        q[h:] = original[h:]
    if version == 4:
        # A higher grasp places the held roof lower relative to the hand. Keep
        # the shift until release so as not to intentionally lower the roof
        # onto the bridge while clamped. No scene data or per-case correction.
        dz = height_offset(model)
        ref = q[n+1:-1]
        p, R = forward(ref)
        p[:, 2] += dz[n+1:-1]
        q[n+1:-1] = decode(ref, p, R)
    result = np.column_stack([q, model["grip"]]).astype(np.float32)
    if not np.isfinite(result).all():
        raise ValueError("Non-finite action prediction")
    return result


def model_version(weights):
    """Fail closed if model metadata and the decoder disagree."""
    def scalar(name):
        x = weights.get(name)
        if not isinstance(x, np.ndarray) or x.shape != () or x.dtype.kind not in "iu":
            raise ValueError(f"Expected an integer scalar for {name}")
        return int(x)

    version = scalar("version")
    if version not in (1, 2, 3, 4):
        raise ValueError(f"Unsupported version {version}")
    if (version == 1 and "sigma" in weights) or (version >= 2 and scalar("sigma") != 4):
        raise ValueError("Unexpected smoothing settings")
    for key in ("beta", "xy0", "mean_p", "mean_R", "reference", "gains", "grip"):
        value = weights.get(key)
        if not isinstance(value, np.ndarray) or value.dtype.kind != "f" or not np.isfinite(value).all():
            raise ValueError(f"Missing or invalid {key}")
    n = weights["grip"].size
    shapes = dict(mean_p=(n, 3), mean_R=(n, 3, 3), gains=(n, 2), reference=(n, 7),
                  xy0=(2, 2), beta=(2, 5), grip=(n,), events=(2,), version=(), startup_end=())
    if version >= 2:
        shapes["sigma"] = ()
    if version == 4:
        shapes["grasp_raise_m"] = ()
        raise_m = weights.get("grasp_raise_m")
        if (not isinstance(raise_m, np.ndarray) or raise_m.shape != () or raise_m.dtype.kind != "f"
                or float(raise_m) != .005):
            raise ValueError("Unexpected grasp height setting")
    if set(weights) != set(shapes) or any(weights[k].shape != shape for k, shape in shapes.items()):
        raise ValueError("Unexpected weight keys or shapes")
    events = weights["events"]
    grip = weights["grip"]
    if (n < 3 or events.dtype.kind not in "iu" or not np.isin(grip, [-1., 1.]).all() or grip[0] != 1.
            or not np.array_equal(np.flatnonzero(np.diff(grip)) + 1, events)
            or not 0 < scalar("startup_end") == events[0]//2
            or (version >= 3 and events[0] < 3) or (version == 4 and events[1] >= n-1)):
        raise ValueError("Inconsistent opening and closing schedule")
    return version


class VisualIL:
    """Single environment, one predict call per 60 Hz step. The checkpoint selects its decoder."""

    def __init__(self, checkpoint, *, expected_version=None):
        path = Path(checkpoint)
        with np.load(path/"model.npz" if path.is_dir() else path, allow_pickle=False) as f:
            self.model = dict(f)
        self.version = model_version(self.model)
        if expected_version is not None and (type(expected_version) is not int or self.version != expected_version):
            raise ValueError("Requested version and stored decoder disagree")
        self.reset()

    def reset(self):
        self.counter = 0
        self.uv = None
        self.commands = None

    def predict(self, front_rgb, wrist_rgb, joint_pos):
        """Only the first call reads front RGB and the starting joints. Wrist RGB is unused."""
        if self.commands is None:
            q0 = np.asarray(joint_pos, dtype=np.float64)
            if q0.shape != (9,) or not np.isfinite(q0).all():
                raise ValueError("Expected nine measured Franka joints")
            self.uv = features(front_rgb)
            self.commands = trajectory(self.uv, q0, self.model)
        action = self.commands[min(self.counter, len(self.commands)-1)].copy()
        self.counter += 1
        return action


def _digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4*1024**2), b""):
            h.update(chunk)
    return h.hexdigest()


def read_demonstrations(dataset):
    """Read a single fixed-length LeRobot shard. No object positions or state columns."""
    import av
    import pyarrow.parquet as pq

    dataset = Path(dataset)
    video_name = "videos/observation.images.front"
    video, = (dataset/video_name).rglob("*.mp4")
    source, = (dataset/"data").rglob("*.parquet")
    metadata, = (dataset/"meta/episodes").rglob("*.parquet")
    episodes = pq.read_table(metadata, columns=[
        "episode_index", "length", "dataset_from_index", "dataset_to_index",
        f"{video_name}/from_timestamp", f"{video_name}/to_timestamp",
    ]).to_pylist()
    table = pq.read_table(source, columns=["episode_index", "frame_index", "action"])
    count = len(episodes)
    steps = int(episodes[0]["length"])
    np.testing.assert_array_equal(table["episode_index"].to_numpy(), np.repeat(np.arange(count), steps))
    np.testing.assert_array_equal(table["frame_index"].to_numpy(), np.tile(np.arange(steps), count))
    a = np.asarray(table["action"].to_pylist(), dtype=float).reshape(count, steps, 8)
    uv = []
    with av.open(str(video)) as stream:
        s = stream.streams.video[0]
        s.thread_count = 4
        if s.average_rate != 60:
            raise ValueError("Expected video at 60 frames per second")
        for i, row in enumerate(episodes):
            start = i*steps
            if row["episode_index"] != i or row["length"] != steps:
                raise ValueError("Episode IDs and lengths must match the actions")
            for key, offset in (("from", start), ("to", start+steps)):
                if (row[f"dataset_{key}_index"] != offset
                        or abs(60*row[f"{video_name}/{key}_timestamp"] - offset) > 1e-4):
                    raise ValueError("Video/action boundary mismatch")
            stream.seek(int(start/60/s.time_base), stream=s, backward=True)
            frame = next(f for f in stream.decode(video=0) if round(f.time*60) >= start)
            if abs(frame.time*60-start) > 1e-4:
                raise ValueError("Missing first frame")
            uv.append(features(frame.to_ndarray(format="rgb24")))
    sources = {p.relative_to(dataset).as_posix(): _digest(p) for p in (source, metadata, video)}
    return np.array(uv), a, sources


def losses(uv, actions, model):
    """In-sample regression losses on teacher FK before solving redundant joints."""
    p, _ = forward(actions[:, :, :7])
    anchors = map_pixels(uv, model["beta"])
    delta = model["gains"] @ (anchors-model["xy0"])
    diff = model["mean_p"][None, :, :2] + delta - p[:, :, :2]
    event_errors = np.linalg.norm(diff[:, model["events"]], axis=2)*1000
    active = diff[:, int(model["startup_end"]):]
    return dict(xy_mse_m2=float(np.mean(diff**2)), active_xy_mse_m2=float(np.mean(active**2)),
                close_mean_mm=float(event_errors[:, 0].mean()), release_mean_mm=float(event_errors[:, 1].mean()),
                grip_mismatch_rows=int(np.sum(model["grip"] != actions[:, :, 7])))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--version", type=int, choices=(1, 2, 3, 4), default=1,
                        help="1 original (default), 2 smoothed, 3 quintic approach, 4 raised grasp")
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError("Use a new output directory to preserve earlier models")
    uv, a, sources = read_demonstrations(args.dataset)
    model = fit(uv, a, version=args.version)
    report = dict(version=model_version(model), numpy=np.__version__, episodes=len(a),
                  rows=int(np.prod(a.shape[:2])), dataset=args.dataset.name,
                  source_sha256=sources, policy_sha256=_digest(Path(__file__)),
                  train=losses(uv, a, model), events=model["events"].tolist(),
                  input="First front RGB and measured initial arm joints only")
    if args.version >= 3:
        report["approach"] = dict(start_row=int(model["startup_end"]), stop_row=int(model["events"][0]),
                                  coordinate="hand Z in robot base", polynomial="10t^3 - 15t^4 + 6t^5",
                                  sigma_steps=int(model["sigma"]))
        if args.version == 3:
            report["approach"]["closed_suffix"] = "v2 exactly"
        else:
            report["approach"].update(added_raise_m=float(model["grasp_raise_m"]),
                                      maintain_through_row=int(model["events"][1]), return_row=len(model["grip"])-1)
    args.out.mkdir(parents=True)
    np.savez_compressed(args.out/"model.npz", **model)
    report["model_sha256"] = _digest(args.out/"model.npz")
    text = json.dumps(report, indent=2, allow_nan=False)
    (args.out/"training.json").write_text(text+"\n", encoding="utf8")
    print(text)


if __name__ == "__main__":
    main()
