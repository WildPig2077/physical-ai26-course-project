"""Single calibrated RGB. Estimate an upright bridge and a triangular-end-resting roof.

The two triangle orientations and an upright alternative compete in pixel space.
No reset goals, object state, semantic mask or case ordering enter this module.
"""
import numpy as np

from scripts.diagnostics import house_xy_yaw_contour as visible
from scripts.diagnostics import house_xy_yaw_vision as ref

# Centre is the box centre used by the yaw planner, not the triangle centroid.
# In this local frame the ridge points toward +Y when the roll is -90 degrees.
SIDE = np.array([[x, -.017678, z] for x in (-.035355, .035355) for z in (0., .035390)]
                + [[0., .017678, z] for z in (0., .035390)])
REVERSE = SIDE * [1., -1., 1.]


def _error(edge, xy, yaw, shape, p):
    vertices = ref.corners(np.array([[*xy, yaw]], dtype=float), shape, p)
    n, h = visible._planes(vertices)
    residual = (edge @ n[0].T - h[0]).max(-1)
    return float(np.log1p((residual/.7)**2).mean()), float(np.abs(residual).mean())


def estimate(rgb, pos_m, quat_wxyz, intrinsics):
    """Return an estimate, yaw in [0,180), signed roll, and a decision for the nudge."""
    if not isinstance(rgb, np.ndarray) or rgb.shape != (480,640,3) or rgb.dtype != np.uint8:
        raise ValueError("Expected a 640x480 uint8 front RGB")
    p = ref.projection(pos_m, quat_wxyz, intrinsics)
    if p.shape != (3,4) or not np.isfinite(p).all():
        raise ValueError("Invalid calibration")
    r, g, b = rgb.astype(np.int16).transpose(2,0,1)
    red = (r-g > 40) & (r-b > 40) & (g-b < 25)
    green = (g-r > 50) & (g-b > 50)
    roof = visible._outline(red, green)
    bridge = visible._fit(visible._outline(green, red), ref.SHAPES["green"], p)
    out = dict(ok=False, reason="missing_red", red_xy=None, red_yaw_deg=None, roll_deg=None,
               green_xy=bridge["xy_m"] if bridge else None,
               green_yaw_deg=bridge["yaw_deg"] if bridge else None, green=bridge)
    if roof is None or len(roof[0]) < 20:
        return out
    scores = []
    # Fitter folds angles into a half-turn. Check both ridge signs again after
    # refinement so that wrapping at 0/180 degrees cannot silently reverse a push.
    for seed in (SIDE, REVERSE):
        estimate = visible._fit(roof, seed, p)
        xy, yaw = estimate["xy_m"], estimate["yaw_deg"]
        for roll, shape in ((-90., SIDE), (90., REVERSE)):
            loss, error = _error(roof[0], xy, yaw, shape, p)
            scores.append((loss, error, roll, yaw, xy))
    loss, error, roll, yaw, xy = min(scores)
    upright = visible._fit(roof, ref.SHAPES["red"], p)
    upright_loss, upright_error = _error(roof[0], upright["xy_m"], upright["yaw_deg"], ref.SHAPES["red"], p)
    out.update(red_xy=xy, red_yaw_deg=yaw, roll_deg=roll, red_loss=loss, red_edge_error_px=error,
               upright_loss=upright_loss, upright_edge_error_px=upright_error,
               red_visible_edges=len(roof[0]), red_color_pixels=roof[2], red_excluded_interface=roof[3])
    if bridge is None:
        out["reason"] = "missing_green"
    elif upright_loss <= loss:
        out["reason"] = "upright_more_likely"
    elif error > 1.5 or bridge["edge_error_px"] > 1.5:
        out["reason"] = "poor_fit"
    else:
        out.update(ok=True, reason="side")
    return out
