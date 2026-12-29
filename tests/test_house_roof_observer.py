"""Synthetic silhouette tests for the front-only roof-roll observer."""
import json

import numpy as np
import pytest

from scripts.diagnostics.house_righting import roof_observer as observer


def calibration():
    # Camera looking toward -Y, pitched down without optical roll.
    s, c = np.sin(.18) / np.sqrt(2), np.cos(.18) / np.sqrt(2)
    return dict(pos_m=[3.30, 2.55, 1.10], quat_wxyz=[c, s, s, -c],
                intrinsics=[[920., 0., 320.], [0., 920., 240.], [0., 0., 1.]])


def silhouette(turn, *, yaw=0., gray_patch=False):
    # Construct the triangle prism independently of the observer's search.
    # Rotate the fallen object about its lower edge, move it onto the table.
    angle, theta = np.radians([turn, yaw])
    x, y, z = np.array([(i, j, k) for k in (0., .035390) for i, j in
                        ((-.035355, 0.), (.035355, 0.), (0., .035356))]).T
    y, z = (y * np.cos(angle) - z * np.sin(angle),
            y * np.sin(angle) + z * np.cos(angle))
    xyz = np.array([3.38 + np.cos(theta)*x - np.sin(theta)*y,
                    .85 + np.sin(theta)*x + np.cos(theta)*y, .364+z]).T
    projection = observer.ref.projection(**calibration())
    uvw = xyz @ projection[:, :3].T + projection[:, 3]
    uv = uvw[:, :2] / uvw[:, 2:]
    # For a convex polygon, every foreground pixel lies on the interior
    # side of every supporting line through two projected vertices.
    rgb = np.full((480, 640, 3), [211, 186, 154], np.uint8)
    lo = np.floor(uv.min(0)).astype(int)
    hi = np.ceil(uv.max(0)).astype(int)
    y, x = np.mgrid[lo[1]:hi[1], lo[0]:hi[0]]
    p = np.stack([x+.5, y+.5], axis=-1)
    mask = np.ones(x.shape, bool)
    for i, j in zip(*np.triu_indices(len(uv), 1)):
        n = (uv[i]-uv[j])[::-1] * [1., -1.]
        distance = (uv-uv[i]) @ n
        if distance.max() <= 1e-8:
            mask &= (p - uv[i]) @ n <= 0
        if distance.min() >= -1e-8:
            mask &= (p - uv[i]) @ n >= 0
    rgb[y[mask], x[mask]] = [218, 77, 75]
    if gray_patch:
        mid = (lo+hi)//2
        rgb[lo[1]:mid[1], mid[0]-3:mid[0]+3] = [147, 147, 147]
    return rgb


def detect(rgb, **kwargs):
    params = dict(**calibration(), red_xy=[3.38, .87], red_yaw_deg=0., roll_deg=-90.)
    return observer.estimate_turn(rgb, **{**params, **kwargs})


@pytest.mark.parametrize("angle", [0., 28., 70., 90.])
def test_roll_on_table(angle):
    out = detect(silhouette(angle, yaw=-8., gray_patch=True))
    assert out["observed"] and abs(out["turn_deg"]-angle) <= 3.
    assert out["edge_count"] >= 20 and out["mean_edge_error_px"] < 1.
    assert 0. <= out["low_deg"] <= out["high_deg"] <= 90.
    assert out["loss"] >= 0
    json.dumps(out, allow_nan=False)


def test_side_representatives_are_equivalent():
    rgb = silhouette(30.)
    a = detect(rgb)
    b = detect(rgb, red_yaw_deg=180., roll_deg=90.)
    assert a["observed"] and b["observed"]
    assert a["turn_deg"] == b["turn_deg"]


def test_missing_cannot_mean_fallen_or_upright():
    rgb = silhouette(0.)
    for out in (detect(None), detect(rgb, red_xy=None), detect(np.zeros_like(rgb)),
                detect(rgb, red_xy=[3.0, .87])):
        assert not out["observed"] and out["turn_deg"] is None and out["loss"] is None
        assert out["reason"] != "fit"
        json.dumps(out, allow_nan=False)


def test_bad_calibration_or_invalid_pose_cannot_score():
    rgb = silhouette(0.)
    with pytest.raises(ValueError):
        detect(rgb.astype(float))
    with pytest.raises(ValueError):
        detect(rgb, roll_deg=0.)
    with pytest.raises(ValueError):
        detect(rgb, intrinsics=np.zeros((3, 3)))
    with pytest.raises(ValueError):
        detect(rgb, red_xy=[np.nan, 0.])
