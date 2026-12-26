"""Render the four #35 overlays and measure the 12 fully visible block projections."""

import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from pxr import Usd, UsdGeom
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "packages/simulator/assets/scenes/living_room/objects"
FRAMES = ROOT / "docs/entry-level/ground-truth/object-frames.json"
NAMES = ("green_block", "blue_block", "red_block")


def visible_mesh(meta):
    for key, digest in (("visual_asset", "visual_sha256"), ("asset", "hash_sha256")):
        if key in meta:
            path, = ASSETS.rglob(meta[key])
            if hashlib.sha256(path.read_bytes()).hexdigest() != meta[digest]:
                raise ValueError(f"Asset version mismatch: {path}")
    stage = Usd.Stage.Open(str(path))
    cache = UsdGeom.XformCache()
    root = cache.GetLocalToWorldTransform(stage.GetDefaultPrim())
    prim, = [p for p in stage.Traverse() if p.IsA(UsdGeom.Mesh)
             and UsdGeom.Imageable(p).ComputeVisibility() != "invisible"]
    mesh = UsdGeom.Mesh(prim)
    matrix = np.asarray(cache.GetLocalToWorldTransform(prim) * root.GetInverse())
    points = np.array(mesh.GetPointsAttr().Get(), dtype=float)
    # USD uses row vectors. Keep root scale once, excluding world rotation and translation.
    points = (points @ matrix[:3, :3] + matrix[3, :3]) * np.linalg.norm(np.asarray(root)[:3, :3], axis=1)
    ids = np.array(mesh.GetFaceVertexIndicesAttr().Get())
    triangles = []
    start = 0
    for count in mesh.GetFaceVertexCountsAttr().Get():
        for j in range(start + 1, start + count - 1):
            triangles.append([ids[start], ids[j], ids[j + 1]])
        start += count
    return transform(np.asarray(meta["T_O_R"]), points), np.asarray(triangles)


def pose(values):
    matrix = np.eye(4)
    matrix[:3, :3] = Rotation.from_quat(np.roll(values[3:], -1)).as_matrix()
    matrix[:3, 3] = values[:3]
    return matrix


def transform(matrix, points):
    return points @ matrix[:3, :3].T + matrix[:3, 3]


def project(k, xyz):
    if np.any(xyz[:, 2] <= 0):
        raise ValueError("These calibration views require positive optical depth")
    pixels = xyz @ k.T
    return pixels[:, :2] / pixels[:, 2:]


def raster(k, points, triangles):
    """Nearest surface depth by perspective-correct interpolation at pixel centers."""
    uv = project(k, points)
    depth = np.full((480, 640), np.inf)
    for ids in triangles:
        vertices = uv[ids]
        x0, y0 = np.maximum(0, np.floor(vertices.min(axis=0)).astype(int))
        x1, y1 = np.minimum([640, 480], np.ceil(vertices.max(axis=0)).astype(int))
        if x0 >= x1 or y0 >= y1:
            continue
        a, b, c = vertices
        u, v = b - a, c - a
        det = u[0] * v[1] - u[1] * v[0]
        if abs(det) < 1e-8:
            continue
        x = np.arange(x0, x1)[None, :] + .5 - a[0]
        y = np.arange(y0, y1)[:, None] + .5 - a[1]
        t, s = (x*v[1] - y*v[0])/det, (y*u[0] - x*u[1])/det
        keep = (t >= 0) & (s >= 0) & (t+s <= 1)
        za, zb, zc = points[ids, 2]
        region = depth[y0:y1, x0:x1]
        region[keep] = np.minimum(region[keep], 1 / ((1-t[keep]-s[keep])/za + t[keep]/zb + s[keep]/zc))
    return depth


def center(mask):
    y, x = np.nonzero(mask)
    return np.array([x.mean() + .5, y.mean() + .5])


def inner(mask):
    return cv2.erode(mask.astype("uint8"), np.ones((3, 3), "uint8")).astype(bool)


def estimate(k, rotated, triangles, mask, z):
    """Fit translation from silhouette and surface depth with known orientation."""
    xy = center(mask)
    obs = np.median(z[inner(mask) & np.isfinite(z) & (z > 0)])
    ray = np.linalg.inv(k) @ np.r_[xy, 1.]
    translation = ray * (obs + .018)
    for _ in range(6):
        surf = raster(k, rotated + translation, triangles)
        core = inner(np.isfinite(surf))
        if not core.any():
            raise ValueError("No projected surface for translation fit")
        translation += ray * (obs - np.median(surf[core]))
        translation[:2] += (xy - center(np.isfinite(surf))) * translation[2] / np.diag(k)[:2]
    return translation


def measure(stem, frames, meshes):
    with np.load(stem.with_suffix(".npz"), allow_pickle=False) as raw:
        d = dict(raw)
    labels = json.loads(stem.with_suffix(".json").read_text(encoding="utf8"))
    rgb = Image.open(stem.with_suffix(".png")).convert("RGB")
    if int(d["step"]) != 126 or rgb.size != (640, 480) or d["z"].shape != (480, 640) or d["mask"].shape != (480, 640):
        raise ValueError(f"Unexpected step or dimensions: {stem}")
    h, s, v = cv2.split(cv2.cvtColor(np.asarray(rgb), cv2.COLOR_RGB2HSV))
    colors = [(h >= 44) & (h <= 77), (h >= 102) & (h <= 139), (h <= 7) | (h >= 170)]
    k, camera, z = d["K"].astype(float), pose(d["pose"]), d["z"]
    rows, axes, fits = {}, [], {}
    for i, name in enumerate(NAMES):
        ids = [int(key) for key, val in labels.items() if f"/{name}/" in str(val) + "/"]
        mask = np.isin(d["mask"], ids)
        points, triangles = meshes[name]
        obj = np.linalg.inv(camera) @ pose(d["obj"][i]) @ frames[name]["T_R_O"]
        xyz = transform(obj, points)
        projected = raster(k, xyz, triangles)
        silhouette = np.isfinite(projected)
        valid = inner(mask & silhouette) & np.isfinite(z) & (z > 0)
        count, components, stats, _ = cv2.connectedComponentsWithStats(
            ((s > 60) & (v > 60) & colors[i]).astype(np.uint8)
        )
        if count < 2 or not valid.any():
            raise ValueError(f"{stem}: missing color, instance or valid depth for {name}")
        color = components == (stats[1:, 4].argmax() + 1)
        rows[name] = {
            "iou": float((mask & silhouette).sum() / (mask | silhouette).sum()),
            "rgb_centroid_px": float(np.linalg.norm(center(color) - center(mask))),
            "valid_depth": int(valid.sum()),
            "depth_p95_um": float(np.percentile(np.abs(z[valid] - projected[valid]), 95) * 1e6),
        }
        fit = estimate(k, xyz - obj[:3, 3], triangles, mask, z)
        fits[name] = transform(camera, fit)
        axes.append(project(k, transform(obj, np.vstack([np.zeros(3), np.eye(3) * .056]))))
    return rgb, axes, fits, {"frame": int(d["frame"]), "step": int(d["step"]), "objects": rows}


def overlay(rgb, axes, tag, camera):
    """Draw axes in the reference crops. Text shifts only affect annotations."""
    wrist = camera == "wrist"
    scale = 5 if wrist else 7
    image = rgb.resize((640 * scale, 480 * scale), Image.Resampling.BICUBIC)
    draw = ImageDraw.Draw(image)
    size = int(scale * (13 if wrist else 8.5))
    try:
        font = ImageFont.truetype("arialbd.ttf", size)
    except OSError:
        font = ImageFont.load_default(size=size)
    ink = "#0d1928"
    colors = ["#ff4949", "#46f891", "#419bff"]
    offsets = {
        "table": {(0, 2): [12, -2], (1, 2): [6, 12], (2, 2): [9, -8], (2, 0): [11, 5]},
        "yaw": {(0, 2): [-1, -11], (1, 2): [3, -12], (2, 2): [12, 0], (2, 0): [6, -10]},
    }

    def pt(x):
        return tuple(np.rint(x * scale).astype(int))

    def unit(x):
        return x / max(np.linalg.norm(x), 1e-12)

    for i, points in enumerate(axes):
        origin = points[0]
        for j in np.argsort(-np.linalg.norm(points[1:] - origin, axis=1)):
            end = points[j + 1]
            direction = unit(end - origin)
            normal = np.array([-direction[1], direction[0]])
            height = min(7 if wrist else 4.3, np.linalg.norm(end - origin) * .42)
            width = 2.6 if wrist else 1.65
            for pad, color in [(width * .41, ink), (0, colors[j])]:
                tip = end + 1.45 * pad * direction
                base = end - direction * (height + pad)
                edge = normal * (height * .54 + pad * 1.15)
                draw.line([pt(origin), pt(end - direction * height * .78)], fill=color,
                          width=round((width + pad * 2) * scale))
                draw.polygon([pt(tip), pt(base + edge), pt(base - edge)], fill=color)
        for j, end in enumerate(points[1:]):
            shift = unit(end - origin) * (11 if wrist else 7.2)
            pos = end + (offsets[tag].get((i, j), shift) if wrist else shift)
            draw.text(pt(pos), "XYZ"[j], font=font, fill=colors[j], stroke_fill=ink,
                      stroke_width=round((1.55 if wrist else .95) * scale), anchor="mm")
        for radius, color in [(3.5 if wrist else 2.35, ink), (2.0 if wrist else 1.35, "white")]:
            draw.ellipse([pt(origin - radius), pt(origin + radius)], fill=color)
    box = (187, 55, 631, 332) if wrist else (145, 236, 410, 371)
    crop = image.crop(tuple(x * scale for x in box))
    size = tuple(x // scale * (3 if wrist else 5) for x in crop.size)
    return crop.resize(size, Image.Resampling.LANCZOS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    frames = json.loads(FRAMES.read_text(encoding="utf8"))["objects"]
    meshes = {name: visible_mesh(frames[name]) for name in NAMES}
    args.out.mkdir(parents=True, exist_ok=False)
    report = {}
    for tag in ("table", "yaw"):
        report[tag], fits = {}, {}
        for camera in ("front", "wrist"):
            stem = args.raw / f"{tag}-126-{camera}"
            rgb, axes, fits[camera], row = measure(stem, frames, meshes)
            report[tag][camera] = row
            overlay(rgb, axes, tag, camera).save(args.out / f"{tag}-{camera}.png")
            print(stem.name, "IoU", [round(item["iou"], 4) for item in row["objects"].values()])
        report[tag]["delta_mm"] = {
            n: float(np.linalg.norm(fits["front"][n] - fits["wrist"][n]) * 1000) for n in NAMES
        }
    (args.out / "metrics.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf8")


if __name__ == "__main__":
    main()
