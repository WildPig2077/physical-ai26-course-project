"""Rebuild the full commands from the calibrated IK teacher, before running any simulator."""

import argparse
import csv
import hashlib
from pathlib import Path

import numpy as np
from scipy.interpolate import CubicSpline
from scipy.spatial.transform import Rotation as R

REFERENCE_SHA = "e709b24cbb75d46a89ed16ea4df02c7fc0a072c39fbcf6cfdeda683b7bfdaf38"
ATTEMPTS = (
    Path(__file__).resolve().parents[3]
    / "docs/entry-level/blockil/teacher-attempts.csv"
)
# Camera recording seed, parallel lanes, number of successive batches.
BATCHES = {
    "proof01": (27513, 2, 1),
    "prod01": (27581, 5, 2),
    "glow01": (48217, 4, 1),
    "glow02": (48218, 8, 1),
    "upper01": (38771, 5, 1),
}


def retarget(params, xyz):
    """Use post-step 10 root positions to translate the three pickup segments.

    The blue cylinder, green bridge and red prism are picked in that order.
    Preserve orientation via damped IK. Fade each correction back to the
    original transfer before release. The prism alone has a +3 mm Z offset.
    """
    base = np.array([[0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]])
    A = params["cmd"].astype(np.float64)
    tim = np.arange(len(A))
    pick = [318, 842, 1366]
    order = [1, 0, 2]

    def fk(q):
        n = len(q)
        s = np.sin(q)
        c = np.cos(q)
        rz = np.zeros((n, 7, 3, 3))
        rz[:, :, 2, 2] = 1.0
        rz[:, :, 0, 0] = rz[:, :, 1, 1] = c
        rz[:, :, 1, 0] = s
        rz[:, :, 0, 1] = -s
        p = np.broadcast_to([3.3, 0.35, 0.28], (n, 3))
        r = np.broadcast_to(base, (n, 3, 3))
        origins = []
        axes = []
        for j, (dr, m) in enumerate(
            zip(params["joint_offsets"], params["joint_rotations"])
        ):
            p = p + r @ dr
            r = r @ m
            if j < 7:
                origins.append(p)
                axes.append(r[:, :, 2])
                r = r @ rz[:, j]
        axes = np.stack(axes, axis=1)
        J = np.concatenate(
            (np.cross(axes, p[:, None, :] - np.stack(origins, axis=1)), axes), axis=2
        )
        return p, r, J

    def shift(q, dx):
        p0, r0, j = fk(q)
        t = p0 + dx
        damping = 2e-5 * np.eye(6)
        p, r = p0, r0
        for _ in range(6):
            dp = t - p
            dr = R.from_matrix(r0 @ r.transpose(0, 2, 1)).as_rotvec()
            dq = (
                j
                @ np.linalg.solve(
                    j.transpose(0, 2, 1) @ j + damping,
                    np.column_stack((dp, dr))[:, :, None],
                )
            )[:, :, 0]
            q = np.clip(q + dq, params["lo"] + 0.003, params["hi"] - 0.003)
            p, r, j = fk(q)
        return q, np.linalg.norm(t - p, axis=1)

    def smooth(t):
        u = np.clip(t, 0.0, 1.0)
        return u**3 * (10 - 15 * u + 6 * u**2)

    def generate(obj):
        n = len(obj)
        drop = np.zeros((3, 3))
        adj = np.zeros((3, 3))
        adj[2, 2] = 0.003
        out = np.repeat(A[:, None, :], n, axis=1)
        errs = []
        for i, k in zip(order, pick):
            d = obj[:, i, :3] - params["initial"][i, :3] + adj[i]
            a, b = k - 138, k + 164
            ix = np.arange(a, b + 1, 2)
            mix = smooth((ix - k - 42) / 112)
            diff = (1 - mix[:, None, None]) * d[None] + mix[:, None, None] * drop[i]
            ref = np.repeat(A[ix, None, :7], n, axis=1)
            q, err = shift(ref.reshape(-1, 7), diff.reshape(-1, 3))
            dl = q.reshape(ref.shape) - ref
            out[a : b + 1, :, :7] += CubicSpline(ix, dl, axis=0)(np.arange(a, b + 1))
            ia = 10 if i == 1 else a - 138
            out[ia:a, :, :7] += (
                dl[0] * smooth((tim[ia:a] - ia) / (a - ia))[:, None, None]
            )
            ib = k + 248
            out[b + 1 : ib, :, :7] += dl[-1]
            if ib < len(A):
                out[ib : ib + 138, :, :7] += (
                    dl[-1]
                    * (1 - smooth((tim[ib : ib + 138] - ib) / 138))[:, None, None]
                )
            errs.append(err.reshape(-1, n).max(0))
        return out.astype("f"), np.stack(errs, 1)

    return generate(xyz)


def prepare(reference, run):
    if hashlib.sha256(reference.read_bytes()).hexdigest() != REFERENCE_SHA:
        raise ValueError("Use the pinned teacher reference.npz")
    with np.load(reference, allow_pickle=False) as f:
        params = dict(f)
    with ATTEMPTS.open(encoding="utf8") as f:
        rows = [row for row in csv.DictReader(f) if row["run"] == run]
    _seed, n, batches = BATCHES[run]
    expected = [(f"trace{b}", str(i)) for b in range(batches) for i in range(n)]
    if [(r["batch"], r["lane"]) for r in rows] != expected:
        raise ValueError("Unexpected attempt order")

    def positions(when, names):
        return np.array(
            [
                [[r[f"{when}_{obj}_{axis}"] for axis in "xyz"] for obj in names]
                for r in rows
            ],
            dtype=np.float32,
        )

    objects = ["green", "blue", "red", "box"]
    xyz = positions("step10", objects[:3])
    cmd, errors = retarget(params, xyz)
    if cmd.shape != (1615, len(rows), 8) or not np.isfinite(cmd).all():
        raise ValueError("Unexpected command sequence")
    for i, row in enumerate(rows):
        if hashlib.sha256(cmd[:, i].tobytes()).hexdigest() != row["cmd_sha256"]:
            raise ValueError(f"Command digest mismatch in {run}, lane index {i}")
    print(
        f"{run} matched {len(rows)} command digests, max IK residual {errors.max():.2g} m"
    )
    # The calibrated reference describes an earlier task. Use the recorded
    # default asset orientations and joints from the actual teacher runs.
    upright = [0.70710677, 0, 0, 0.70710677]
    prism = [0.2678794, -0.27329937, 0.6521485, 0.6544085]
    rot = np.tile(
        np.array([upright, upright, prism, upright], dtype=np.float32),
        (len(rows), 1, 1),
    )
    init = np.concatenate([positions("reset", objects), rot], axis=-1)
    q = np.tile(
        np.array(
            [0, -np.pi / 4, 0, -3 * np.pi / 4, 0, np.pi / 2, np.pi / 4, 0.04, 0.04],
            dtype=np.float32,
        ),
        (len(rows), 1),
    )
    return rows, init, q, cmd


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    args = parser.parse_args()
    for name in BATCHES:
        prepare(args.reference, name)
