"""One front RGB estimate of roof rotation relative to its triangle-end rest.

This reports a pose, not a success decision. The prism must remain seated on
the table with one longitudinal edge down. The shape is not identifiable
through arbitrary occlusion or in flight. No instance masks or contacts.
"""
from __future__ import annotations

import numpy as np

from scripts.diagnostics import house_xy_yaw_contour as visible
from scripts.diagnostics import house_xy_yaw_vision as ref
from scripts.diagnostics.house_righting.vision import SIDE

# Reference for diagnostics only. Uniform triangular prism and a static pivot.
BALANCE_DEG = float(np.degrees(np.arctan2(.035356 / 3, .017695)))


def _corners(xy_mm, yaw, turn, p):
    """Project a family of rolls, placing the lowest vertex on the table."""
    c, s = np.cos(np.deg2rad(yaw[:, None])), np.sin(np.deg2rad(yaw[:, None]))
    a, b = np.cos(np.deg2rad(turn[:, None])), np.sin(np.deg2rad(turn[:, None]))
    u, v, w = SIDE.T
    w = w - .017695
    y = v * a - w * b
    z = v * b + w * a
    x = xy_mm[:, 0, None] * .001 + c * u - s * y
    y = xy_mm[:, 1, None] * .001 + s * u + c * y
    z = ref.TABLE_M + z - z.min(axis=1, keepdims=True)
    uvw = np.stack([x, y, z], axis=-1) @ p[:, :3].T + p[:, 3]
    if not np.isfinite(uvw).all() or (uvw[:, :, 2] <= 0).any():
        raise ValueError("Projection outside the calibrated front camera")
    return uvw[:, :, :2] / uvw[:, :, 2:]


def _missing(reason):
    return dict(observed=False, reason=reason, turn_deg=None, yaw_change_deg=None,
                xy_mm=None, loss=None, mean_edge_error_px=None, low_deg=None,
                high_deg=None, edge_count=None, removed=None, pixels=None)


def estimate_turn(rgb, *, pos_m, quat_wxyz, intrinsics, red_xy, red_yaw_deg, roll_deg):
    """Fit an RGB silhouette given the pre-push image estimate and calibration.

    Coordinates use metres and WXYZ for the camera. red_xy is the initial
    bounding-box centre in metres. roll_deg is its initial signed side (+/-90).
    turn_deg runs from 0 (on a triangular end) to 90 (upright). low_deg and
    high_deg bound the coarse 5-degree grid with loss within 0.10 of its best
    score. They are a sensitivity diagnostic, not a confidence interval.
    """
    if rgb is None:
        return _missing("missing_rgb")
    if not isinstance(rgb, np.ndarray) or rgb.dtype != np.uint8 or rgb.shape != (480, 640, 3):
        raise ValueError("Expected HWC 640x480 uint8 front RGB")
    if red_xy is None or red_yaw_deg is None or roll_deg is None:
        return _missing("missing_start")
    center = np.asarray(red_xy, dtype=float) * 1000
    if (center.shape != (2,) or not np.isfinite(center).all()
            or not np.isfinite(red_yaw_deg) or roll_deg not in (-90, 90)):
        raise ValueError("Invalid initial side estimate")
    if (np.shape(pos_m) != (3,) or np.shape(intrinsics) != (3, 3)
            or not np.isfinite(pos_m).all() or not np.isfinite(intrinsics).all()):
        raise ValueError("Invalid front calibration")
    p = ref.projection(pos_m, quat_wxyz, intrinsics)
    middle = p[:, 3] + (ref.TABLE_M + .017695) * p[:, 2]
    try:
        inv = np.linalg.inv(np.column_stack([p[:, :2], middle]))
    except np.linalg.LinAlgError as exc:
        raise ValueError("Degenerate front calibration") from exc

    # Exclude foreground interfaces near the grey hand or green bridge.
    r, g, b = rgb.astype(np.int16).transpose(2, 0, 1)
    red = (r - g > 40) & (r - b > 40) & (g - b < 25)
    hand = (abs(r - b) < 14) & (abs(r - g) < 14)
    data = visible._outline(red, hand | ((g - r > 50) & (g - b > 50)))
    if data is None or len(data[0]) < 20:
        return _missing("insufficient_contour")
    edge, support, count, removed = data
    heading = float(red_yaw_deg) + (180. if roll_deg > 0 else 0.)

    def anchor(pixels):
        h = pixels @ inv[:, :2].T + inv[:, 2]
        if (np.abs(h[:, 2]) < 1e-10).any():
            raise ValueError("Invalid table-plane projection")
        return 1000 * h[:, :2] / h[:, 2:]

    def residual(q):
        n, h = visible._planes(_corners(q[:, :2], q[:, 2], q[:, 3], p))
        return edge @ n.swapaxes(1, 2) - h[:, None, :]

    def score(q):
        cost = np.log1p((residual(q).max(2) / .7) ** 2).mean(axis=1)
        cost[np.linalg.norm(q[:, :2] - center, axis=1) > 75] = np.inf
        return cost

    # Use the observed support polygon, then refine XY against visible edges.
    yaws = heading + np.arange(-30, 31, 5)
    angles, turn = np.meshgrid(yaws, np.arange(0, 91, 5))
    angles, turn = angles.flatten(), turn.flatten()
    pixels = np.tile(support @ ref.DIR * 2 / len(ref.DIR), (len(turn), 1))
    for _ in range(2):
        uv = _corners(anchor(pixels), angles, turn, p)
        pixels -= ((uv @ ref.DIR.T).max(axis=1) - support) @ ref.DIR * 2 / len(ref.DIR)
    vertices = _corners(anchor(pixels), angles, turn, p)
    n, h = visible._planes(vertices)
    d = edge @ n.swapaxes(1, 2) - h[:, None, :]
    for _ in range(5):
        k = d.argmax(-1)
        err = np.take_along_axis(d, k[..., None], axis=2)
        jac = n[np.arange(len(n))[:, None], k]
        jt = (jac / (1 + (err / .7) ** 2)).swapaxes(1, 2)
        shift = np.linalg.solve(jt @ jac + 1e-6 * np.eye(2), jt @ err)
        d -= (n @ shift).swapaxes(1, 2)
        pixels += shift[..., 0]

    # Profile each angle separately so flat or competing fits remain visible.
    poses = np.column_stack([anchor(pixels), angles, turn])
    rows = np.arange(len(turn) // len(yaws))
    pick = score(poses).reshape(-1, len(yaws)).argmin(axis=1)
    best = poses.reshape(-1, len(yaws), 4)[rows, pick]
    offsets = np.column_stack((ref.OFFSETS, np.zeros(len(ref.OFFSETS))))
    for step in (3., 1.5, .75, .375):
        choices = best[:, None, :] + offsets[None, :, :] * step
        best = choices[rows, score(choices.reshape(-1, 4)).reshape(len(best), -1).argmin(1)]
    scores = score(best)
    if not np.isfinite(scores).any():
        return _missing("outside_search")
    near = best[scores <= scores.min() + .10, 3]
    q = best[scores.argmin()]
    for step in (2., 1., .5, .25):
        choices = q + np.vstack((np.eye(4), -np.eye(4), np.zeros((1, 4)))) * step
        choices[:, 3] = choices[:, 3].clip(0, 90)
        q = choices[score(choices).argmin()]
    error = np.abs(residual(q[None]).max(2)).mean()
    return dict(observed=True, reason="fit", turn_deg=round(float(q[3]), 3),
                yaw_change_deg=round(float(q[2] - heading), 3), xy_mm=np.round(q[:2], 2).tolist(),
                loss=round(float(score(q[None])[0]), 4), mean_edge_error_px=round(float(error), 4),
                low_deg=float(near.min()), high_deg=float(near.max()),
                edge_count=int(len(edge)), removed=int(removed), pixels=int(count))
