"""Independent CPU checks. No simulator, command trajectories or held-out poses."""
import json

import numpy as np
import pytest

from scripts.diagnostics import house_xy_yaw_contour as contour
from scripts.diagnostics import house_xy_yaw_rollout as rollout
from scripts.diagnostics.house_xy_yaw_vision import SHAPES, angle_error, estimate, predict


def synthetic(yaw):
    # Camera looking along +X, rotated 20 degrees down around its Y axis.
    angle = np.radians(20.)
    s, c = np.sin(angle), np.cos(angle)
    theta = np.radians(yaw)
    u, v = np.cos(theta), np.sin(theta)
    camera = dict(pos_m=[0., 0., 1.], quat_wxyz=[np.cos(angle/2), 0., np.sin(angle/2), 0.],
                  intrinsics=[[900., 0., 320.], [0., 900., 240.], [0., 0., 1.]])
    rgb = np.zeros((480, 640, 3), np.uint8)
    poses = {"red": [1.58, .11], "green": [1.75, -.11]}
    # Rasterize analytically using all pairwise edge normals rather than the estimator.
    for name, (x0, y0) in poses.items():
        a, b, h = SHAPES[name].T
        x, y, z = x0+u*a-v*b, y0+v*a+u*b, .364+h-1.
        depth = c*x-s*z
        points = np.column_stack((320.-900.*y/depth, 240.-900.*(s*x+c*z)/depth))
        edges = points[None]-points[:, None]
        normals = edges.reshape(-1, 2)[:, ::-1]*[1., -1.]
        y, x = np.mgrid[int(points[:, 1].min()):int(points[:, 1].max())+1,
                        int(points[:, 0].min()):int(points[:, 0].max())+1]
        inside = ((np.stack((x, y), axis=-1)+.5) @ normals.T <= (points @ normals.T).max(0)).all(-1)
        rgb[y[inside], x[inside]] = (205, 83, 85) if name == "red" else (5, 184, 8)
    return camera, poses, rgb


@pytest.mark.parametrize("yaw", [0., 21., 72., 91., 123., 155., 179.])
@pytest.mark.parametrize("estimator", [estimate, contour.estimate])
def test_projection_on_synthetic_silhouettes(yaw, estimator):
    camera, poses, rgb = synthetic(yaw)
    estimated = estimator(rgb, **camera)
    for name, truth in poses.items():
        assert np.linalg.norm(np.subtract(estimated[name]["xy_m"], truth)) < .005
        assert angle_error(estimated[name]["yaw_deg"], yaw) < 5.


def test_missing_detection_and_input_boundary(tmp_path):
    camera, _, rgb = synthetic(15.)
    source = tmp_path/"camera.npz"
    result = tmp_path/"blind.json"
    np.savez(source, rgb=[rgb], **camera, case_id="forbidden")
    with pytest.raises(ValueError, match="Only calibrated RGB"):
        predict(source, result)
    np.savez(source, rgb=[np.zeros_like(rgb)], **camera)
    predict(source, result)
    pred = json.loads(result.read_bytes())["predictions"][0]["estimated"]
    assert pred == {"green": None, "red": None}
    with pytest.raises(FileExistsError):
        predict(source, result)
    assert angle_error(179., 1.) == 2.


def test_touching_edges_and_arch_excluded():
    a = np.zeros((64, 64), bool)
    a[10:40, 10:30] = True
    a[30:40, 18:22] = False
    b = np.zeros_like(a)
    b[10:40, 30:40] = True
    edge, _, _, removed = contour._outline(a, b)
    assert removed >= 30 and np.max(edge[:, 0]) < 30
    assert not np.any((edge[:, 1] == 30) & (edge[:, 0] > 18) & (edge[:, 0] < 22))


@pytest.mark.parametrize("visible", [True, False])
def test_estimator_gets_only_rgb_and_calibration(monkeypatch, visible):
    camera, _, rgb = synthetic(22.)
    def observe(frame, **kwargs):
        assert rgb is frame
        assert kwargs == camera
        return "ok"
    monkeypatch.setattr(contour if visible else rollout.vision, "estimate", observe)
    assert rollout.from_image(rgb, dict(camera, mask="no", case_id="no", gt="no"), visible=visible) == "ok"
