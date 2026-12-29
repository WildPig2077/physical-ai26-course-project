"""One calibrated front RGB. Fit the visible outer boundary, excluding colour interfaces."""
import numpy as np

from scripts.diagnostics import house_xy_yaw_vision as ref


def _outline(colour, other):
    y, x = np.nonzero(colour)
    if len(x) < 50:
        return None
    keep = (abs(x-np.median(x)) < 50) & (abs(y-np.median(y)) < 50)
    y, x = y[keep], x[keep]
    if len(x) < 50:
        return None
    # Sample the midpoint of each foreground/background pixel pair.
    rc = np.column_stack((y, x))
    adjacent = rc[:, None] + np.array([[0, 1], [0, -1], [-1, 0], [1, 0]])
    k, j = np.nonzero(~np.pad(colour, 1)[tuple((adjacent+1).transpose(2, 0, 1))])
    outside = adjacent[k, j]
    edges = (rc[k, ::-1]+outside[:, ::-1]+1)*.5
    # Drop concave interior boundaries (the arch) and foreground interfaces
    # within two pixels, allowing one anti-aliased pixel on each object.
    support = ((rc[:, ::-1]+.5) @ ref.DIR.T).max(0)+.5
    exterior = (edges @ ref.DIR.T-support).max(1) >= -1.
    window = np.indices((5, 5)).reshape(2, -1).T
    near = np.pad(other, 3)[tuple((outside[:, None, :]+window+1).transpose(2, 0, 1))].any(1)
    return edges[exterior & ~near], support, len(x), int((exterior & near).sum())


def _planes(uv):
    """Outward supporting lines of the projected convex hull, batched over poses."""
    i, j = np.triu_indices(uv.shape[1], 1)
    n = (uv[:, i]-uv[:, j])[..., ::-1]*[1., -1.]
    n /= np.maximum(1e-12, np.linalg.norm(n, axis=-1, keepdims=True))
    h = (uv[:, i]*n).sum(-1)
    projected = uv @ n.swapaxes(1, 2)
    sign = np.where(projected.mean(1) < h, 1., -1.)
    n *= sign[..., None]
    h *= sign
    hull = ((projected*sign[:, None, :]).max(1) <= h+1e-7) & ((n*n).sum(-1) > .5)
    return n, np.where(hull, h, np.inf)


def _fit(data, vertices, p):
    if data is None or len(data[0]) < 20:
        return None
    edge, support, count, touched = data
    middle_z = ref.TABLE_M + .5*vertices[:, 2].max()
    inv = np.linalg.inv(np.column_stack((p[:, :2], p[:, 3]+middle_z*p[:, 2])))

    def anchor(uv):
        uvw = uv @ inv[:, :2].T + inv[:, 2]
        return uvw[:, :2]/uvw[:, 2:]

    def residual(a):
        n, h = _planes(ref.corners(a, vertices, p))
        return (edge @ n.swapaxes(1, 2)-h[:, None, :]).max(-1)

    def loss(a):
        return np.log1p((residual(a)/.7)**2).mean(axis=1)

    # Retain the original 180 seeds and the same perspective anchor.
    pixels = np.tile(support @ ref.DIR/len(ref.DIR)*2, (180, 1))
    poses = np.column_stack((anchor(pixels), np.arange(180)))
    for _ in range(2):
        r = (ref.corners(poses, vertices, p) @ ref.DIR.T).max(axis=1)-support
        pixels -= r @ ref.DIR/len(ref.DIR)*2
        poses[:, :2] = anchor(pixels)
    # Recenter each yaw from its visible edges by robust 2D translation.
    n, h = _planes(ref.corners(poses, vertices, p))
    d = edge @ n.swapaxes(1, 2)-h[:, None, :]
    for _ in range(5):
        active = d.argmax(-1)
        err = np.take_along_axis(d, active[..., None], axis=2)
        jac = n[np.arange(len(n))[:, None], active]
        jt = (jac/(1+(err/.7)**2)).swapaxes(1, 2)
        shift = np.linalg.solve(jt @ jac+1e-6*np.eye(2), jt @ err)
        pixels += shift[..., 0]
        d -= (n @ shift).swapaxes(1, 2)
    poses[:, :2] = anchor(pixels)
    best = poses[loss(poses).argmin()]
    for step in (2., 1., .5, .25, .125, .0625):
        candidates = best + ref.OFFSETS*[step/1000, step/1000, step]
        best = candidates[loss(candidates).argmin()]
    return dict(xy_m=best[:2].tolist(), yaw_deg=float(best[2] % 180),
                edge_error_px=float(np.mean(abs(residual(best[None])))), color_pixels=count,
                visible_edges=len(edge), excluded_interface=touched)


def estimate(rgb, *, pos_m, quat_wxyz, intrinsics):
    if rgb.shape != (480, 640, 3) or rgb.dtype != np.uint8:
        raise ValueError("Expected a 640x480 RGB image")
    p = ref.projection(pos_m, quat_wxyz, intrinsics)
    r, g, b = rgb.astype(np.int16).transpose(2, 0, 1)
    red = (r-g > 40) & (r-b > 40) & (g-b < 25)
    green = (g-r > 50) & (g-b > 50)
    return {"red": _fit(_outline(red, green), ref.SHAPES["red"], p),
            "green": _fit(_outline(green, red), ref.SHAPES["green"], p)}
