"""Single front RGB silhouette fit for the upright development pilot.

Separate the inputs, estimate from a calibration/RGB-only batch, then score
the frozen file. No pose, mask, family or case identifier enters estimate().
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
from pathlib import Path

import numpy as np
from PIL import Image

TABLE_M = .364
SHAPES = {
    "red": np.array([[x, y, 0.] for x in (-.035355, .035355) for y in (-.017695, .017695)]
                    + [[0., y, .035356] for y in (-.017695, .017695)]),
    "green": np.array(list(itertools.product((-.03213, .03213), (-.019277, .019277), (0., .038554)))),
}
PHI = np.arange(0, 360, 5)*np.pi/180
DIR = np.stack((np.cos(PHI), np.sin(PHI)), axis=1)
OFFSETS = np.array(list(itertools.product((-1., 0., 1.), repeat=3)))


def rotation(q):
    q = np.asarray(q, float)
    if q.shape != (4,) or not np.isclose(np.linalg.norm(q), 1., atol=.001):
        raise ValueError("Invalid wxyz rotation")
    w, x, y, z = q/np.linalg.norm(q)
    s = np.array([[0., -z, y], [z, 0., -x], [-y, x, 0.]])
    return np.eye(3) + 2*(w*s + s@s)


def projection(pos_m, quat_wxyz, intrinsics):
    """Isaac world camera axes point forward, left, up. Pinhole uses right, down, forward."""
    axes = np.array([[0., -1., 0.], [0., 0., -1.], [1., 0., 0.]])
    m = np.asarray(intrinsics) @ axes @ rotation(quat_wxyz).T
    return m @ np.column_stack((np.eye(3), -np.asarray(pos_m)))


def corners(poses, vertices, p):
    """Project each candidate's vertices. Pose columns are centre X, Y in m and yaw in degrees."""
    x, y, theta = poses.T[:, :, None]
    c, s = np.cos(np.radians(theta)), np.sin(np.radians(theta))
    u, v, h = vertices.T
    xyz = np.stack((x+c*u-s*v, y+s*u+c*v, np.broadcast_to(TABLE_M+h, x.shape[:1]+h.shape)), axis=-1)
    uvw = xyz @ p[:, :3].T + p[:, 3]
    if (uvw[..., 2] <= 0).any():
        raise ValueError("Candidate behind camera")
    return uvw[..., :2]/uvw[..., 2:]


def fit(mask, vertices, p):
    # Pixel centres of the coloured region. Ignore isolated reflections.
    y, x = np.nonzero(mask)
    if len(x) < 50:
        return None
    good = (abs(x-np.median(x)) < 50) & (abs(y-np.median(y)) < 50)
    pts = np.column_stack((x[good], y[good])) + .5
    if len(pts) < 50:
        return None
    # Support functions of the convex silhouette ignore the bridge's inner arch.
    # Half a pixel compensates for sampling the silhouette at pixel centres.
    observed = (pts @ DIR.T).max(axis=0) + .5
    middle_z = TABLE_M + .5*vertices[:, 2].max()
    inv = np.linalg.inv(np.column_stack((p[:, :2], p[:, 3]+middle_z*p[:, 2])))

    def anchor(uv):
        uvw = uv @ inv[:, :2].T + inv[:, 2]
        return uvw[:, :2]/uvw[:, 2:]

    def residual(a):
        return (corners(a, vertices, p) @ DIR.T).max(axis=1)-observed

    def loss(a):
        return np.log1p((residual(a)/.7)**2).mean(axis=1)

    # Enumerate the full half-turn. A translation adds its projection along
    # each unit direction to the support. Reproject to update for perspective.
    pixels = np.tile(observed @ DIR/len(DIR)*2, (180, 1))
    poses = np.column_stack((anchor(pixels), np.arange(180)))
    for _ in range(2):
        pixels -= residual(poses) @ DIR/len(DIR)*2
        poses[:, :2] = anchor(pixels)
    best = poses[loss(poses).argmin()]
    for mm, degrees in ((2., 2.), (1., 1.), (.5, .5), (.25, .25), (.125, .125), (.0625, .0625)):
        candidates = best + OFFSETS*[mm/1000, mm/1000, degrees]
        best = candidates[loss(candidates).argmin()]
    return dict(xy_m=best[:2].tolist(), yaw_deg=float(best[2] % 180),
                support_error_px=float(np.mean(abs(residual(best[None])))), color_pixels=len(pts))


def estimate(rgb, *, pos_m, quat_wxyz, intrinsics):
    """Blind function. Exactly one RGB image, calibrated pose and pinhole matrix."""
    if rgb.shape != (480, 640, 3) or rgb.dtype != np.uint8:
        raise ValueError("Expected a 640x480 RGB image")
    p = projection(pos_m, quat_wxyz, intrinsics)
    r, g, b = rgb.astype(np.int16).transpose(2, 0, 1)
    masks = dict(red=(r-g > 40) & (r-b > 40) & (g-b < 25), green=(g-r > 50) & (g-b > 50))
    return {name: fit(masks[name], vertices, p) for name, vertices in SHAPES.items()}


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def write(path, data):
    with path.open("x", encoding="utf8") as out:
        json.dump(data, out, allow_nan=False, indent=2)
        out.write("\n")


def prepare(folder, path):
    # Only the 48 upright development images. No boundary, side or retained cases.
    records = (folder/"observations.jsonl").read_bytes().splitlines()[:48]
    images, calibration = [], None
    for i, text in enumerate(records):
        camera = json.loads(text)["cameras"]["front"]
        current = {k: camera[k] for k in ("pos_m", "quat_wxyz", "intrinsics")}
        if calibration is not None and current != calibration:
            raise ValueError("Front camera calibration changed")
        calibration = current
        with Image.open(folder/f"ep{i:03d}_start_front.png") as source:
            rgb = np.asarray(source)
        if digest(rgb.tobytes()) != camera["rgb_sha256"]:
            raise ValueError("Front image mismatch")
        images.append(rgb)
    if len(images) != 48:
        raise ValueError("Incomplete upright pilot")
    # The blind batch has neither source ordering nor names.
    images.sort(key=lambda a: digest(a.tobytes()))
    with path.open("xb") as stream:
        np.savez_compressed(stream, rgb=images, **calibration)


def predict(path, result):
    with np.load(path, allow_pickle=False) as z:
        if set(z.files) != {"rgb", "pos_m", "quat_wxyz", "intrinsics"}:
            raise ValueError("Only calibrated RGB is accepted")
        params = {k: z[k] for k in z.files if k != "rgb"}
        predictions = []
        for rgb in z["rgb"]:
            pose = estimate(rgb, **params)
            predictions.append(dict(rgb_sha256=digest(rgb.tobytes()), estimated=pose))
    write(result, dict(scope="Blind RGB only", source_sha256=digest(Path(__file__).read_bytes()),
                       input_sha256=digest(path.read_bytes()), predictions=predictions))


def angle_error(a, b):
    return abs((a-b+90) % 180 - 90)


def score(folder, path, report):
    # Only this stage has access to labels. Retain every failed estimate.
    archive = json.loads(path.read_bytes())
    if archive["source_sha256"] != digest(Path(__file__).read_bytes()):
        raise ValueError("Source changed after prediction")
    by_rgb = {}
    for row in archive["predictions"]:
        by_rgb.setdefault(row["rgb_sha256"], []).append(row["estimated"])
    rows = []
    for i, text in enumerate((folder/"observations.jsonl").read_bytes().splitlines()[:48]):
        item = json.loads(text)
        if item["variant"] != "ABCD"[i % 4] or item["state"]["warmup_steps"] != 5:
            raise ValueError("Missing or reordered development case")
        pred = by_rgb[item["cameras"]["front"]["rgb_sha256"]].pop()
        for obj, axis in (("red", [-2**-.5, -2**-.5, 0]), ("green", [0, 0, 1])):
            key = obj+"_block"
            center = item["measured"]["step5"][key]["center_m"][:2]
            vec = rotation(item["state"]["object_quat_wxyz"][key]) @ axis
            yaw = float(np.degrees(np.arctan2(vec[1], vec[0])) % 180)
            est = pred[obj]
            rows.append(dict(index=i, variant=item["variant"], obj=obj, reference_xy_m=center,
                             reference_deg=yaw, estimate=est,
                             xy_mm=None if est is None else float(np.linalg.norm(np.subtract(center, est["xy_m"]))*1000),
                             yaw_deg=None if est is None else angle_error(est["yaw_deg"], yaw)))
    if len(rows) != 96 or any(by_rgb.values()):
        raise ValueError("Missing or extra predictions")

    def describe(group):
        valid = [r for r in group if r["estimate"] is not None]
        stats = {k: dict(zip(("median", "p90", "max"), np.percentile([r[k] for r in valid], [50, 90, 100]).tolist()))
                 if valid else None for k in ("xy_mm", "yaw_deg")}
        return dict(n=len(group), missing=len(group)-len(valid),
                    within_5mm_and_5deg=sum(r["xy_mm"] <= 5 and r["yaw_deg"] <= 5 for r in valid), **stats)
    summary = {v: {name: describe([r for r in rows if r["obj"] == name and r["variant"] in v])
                   for name in SHAPES} for v in ("A", "B", "C", "D", "ABCD")}
    write(report, dict(scope="Development only", prediction_sha256=digest(path.read_bytes()),
                       summary=summary, errors=rows))
    print(json.dumps(summary, allow_nan=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "predict", "score"))
    parser.add_argument("paths", nargs="+", type=Path)
    args = parser.parse_args()
    if len(args.paths) != (3 if args.stage == "score" else 2):
        parser.error("prepare RESET_DIR RGB.npz | predict RGB.npz PRED.json | score RESET_DIR PRED.json SCORE.json")
    {"prepare": prepare, "predict": predict, "score": score}[args.stage](*args.paths)


if __name__ == "__main__":
    main()
