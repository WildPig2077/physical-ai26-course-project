"""Derive SI and mm measurements from the raw PhysX buffers."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation


def sweep(T, origin, d, r):
    """First distance along a ray for a sphere center. Faces, finite edges and vertices."""
    a, b, c = T.transpose(1, 0, 2)

    def dot(x, y):
        return np.sum(x * y, axis=-1)

    best = np.inf

    def test(t, mask):
        nonlocal best
        ok = mask & (t >= 0.0) & np.isfinite(t)
        if ok.any():
            best = min(best, t[ok].min())

    with np.errstate(divide="ignore", invalid="ignore"):
        n = np.cross(b - a, c - a)
        n = n / np.linalg.norm(n, axis=1)[:, None]
        for sign in [-1, 1]:
            t = (sign * r - dot(origin - a, n)) / dot(n, d)
            p = origin + t[:, None] * d
            test(
                t,
                np.logical_and.reduce(
                    [dot(np.cross(y - x, p - x), n) >= -1e-13 for x, y in [(a, b), (b, c), (c, a)]]
                ),
            )
        for x, y in [(a, b), (b, c), (c, a)]:
            e = y - x
            length = np.linalg.norm(e, axis=1)
            e = e / length[:, None]
            s = origin - x
            along = dot(s, d)
            test(-along - np.sqrt(along**2 - dot(s, s) + r * r), np.ones(len(x), bool))
            v = d - dot(e, d)[:, None] * e
            w = s - dot(e, s)[:, None] * e
            A = dot(v, v)
            B = dot(v, w)
            C = dot(w, w) - r * r
            t = (-B - np.sqrt(B**2 - A * C)) / A
            u = dot(s, e) + t * dot(e, d)
            test(t, (u >= 0) & (u <= length))
    return best


def inertia(T):
    """Integrate signed tetrahedra of a closed mesh at a total mass of 100 g."""
    V = np.linalg.det(T) / 6
    s = T.sum(axis=1)
    c = V @ s / (4 * V.sum())
    M = np.einsum("i,ijk->jk", V, T.transpose(0, 2, 1) @ T + s[:, :, None] * s[:, None, :]) / (
        20 * V.sum()
    ) - np.outer(c, c)
    return c, 0.1 * (np.eye(3) * np.trace(M) - M)


def analyze(folder):
    root = Path(folder)
    meta = json.loads((root / "scene.json").read_text())
    hz = meta["hz"]
    a = np.load(root / "trace.npz")
    params = np.load(root / "parameters.npz")
    pose = a["pose"].astype(float)
    vel = a["vel"].astype(float)
    t = np.arange(len(pose)) / hz
    jaw = a["jaw"]
    normal = a["normal"].reshape(len(t), -1, 3)
    assert all(np.isfinite(a[k]).all() for k in a.files)
    meshes = dict(np.load(root / "meshes.npz"))
    assert np.array_equal(meshes["hull"], meshes["eight"])
    for label in ["fixed", "body", "jaw"]:
        mat = params[label + "_material_properties"].reshape(-1, 3)
        assert np.allclose(mat[mat.any(axis=1)], [0.5, 0.5, 0])
    assert np.allclose(params["fixed_masses"], 0.1)
    assert np.allclose(params["jaw_masses"], 0.1)
    fixed_offsets = {}
    for path, values in zip(params["fixed_paths"], params["fixed_contact_offsets"], strict=True):
        name = meta["assets"][path]
        offsets = np.sort(values[values > 0]) * 1000
        assert np.allclose(fixed_offsets.setdefault(name, offsets), offsets)
    results = []
    for r in meta["trials"]:
        test = r["test"]
        model = r["model"]
        idx = meta["objects"].index(r["body"])
        x = pose[:, idx, :3]
        assert np.max(np.abs(x[:, :2] - np.array(r["org"][:2]))) < 0.98
        v = vel[:, idx, :3]
        rot = Rotation.from_quat(pose[:, idx, 3:])
        com = x + rot.apply(params["body_coms"][idx, :3])
        theta = np.rad2deg((rot * rot[0].inv()).magnitude())
        org = r["org"]
        b = dict(
            run=root.name,
            hz=hz,
            narrow=meta["narrow"],
            swapped=meta["swapped"],
            test=test,
            model=model,
            label=r.get("label", str(r.get("angle", ""))),
        )
        if test in ("probe", "groove", "stack", "gravity", "floor") and model in fixed_offsets:
            b.update(fixed_min_mm=fixed_offsets[model][0], fixed_max_mm=fixed_offsets[model][-1])
        if test == "probe":
            d = r["axis"]
            p = (x - x[0]) @ d + r["radius"]
            hits = np.where(np.linalg.norm(v - v[0], axis=1) > 0.001)[0]
            ref = sweep(meshes[model], np.array(r["start"]), np.array(d), r["radius"]) + r["radius"]
            b.update(travel_mm=1000 * p[-1], hit=int(len(hits) > 0))
            if np.isfinite(ref):
                b.update(visual_mm=ref * 1000)
            if len(hits):
                k = hits[0]
                b.update(first_mm=p[k] * 1000)
                if np.isfinite(ref):
                    b.update(early_mm=(ref - p[k]) * 1000)
        elif test in ["stack", "groove", "floor", "gravity"]:
            if test == "gravity":
                assert abs(1000 * (x[0, 2] - org[2]) - int(r["label"])) < 0.001
                b.update(release_mm=1000 * (x[0, 2] - org[2]), min_z_mm=1000 * (x[:, 2] - org[2]).min())
            if test in ("groove", "gravity") and r["label"] != "bar" and model != "plate":
                ref = sweep(meshes[model], np.array([0.05, 0, 0]), np.array([-1.0, 0, 0]), 0.005)
                b.update(ideal_center_mm=(0.05 - ref) * 1000)
            b.update(
                z_mm=1000 * (x[-1, 2] - org[2]),
                turn_deg=theta[-1],
                end_speed=np.linalg.norm(v[-1]),
                max_turn=theta.max(),
            )
        elif test == "rest":
            H = (meshes[model].reshape(-1, 3) + meta["offsets"][model]) @ np.array(meta["bases"][model]).T
            b.update(
                clearance_mm=1000 * ((rot[-1].apply(H)[:, 2]).min() + x[-1, 2] - org[2]),
                max_turn=theta.max(),
                end_speed=np.linalg.norm(v[-1]),
            )
        elif test == "ramp":
            d = r["axis"]
            ang = np.deg2rad(r["angle"])
            k = t >= 1.1 - 1e-6
            acc = np.polyfit(t[k], v[k] @ d, 1)[0]
            b.update(
                distance_mm=1000 * ((com[-1] - com[hz]) @ d),
                max_turn=theta[hz:].max(),
                acceleration=acc,
                ideal_a=max(0, 9.81 * (np.sin(ang) - 0.5 * np.cos(ang))),
                mu_fit=(np.sin(ang) - acc / 9.81) / np.cos(ang)
                if theta[hz:].max() < 1 and acc > 0.03
                else "",
            )
        elif test == "clamp":
            ij = [meta["pads"].index(p) for p in r["pads"]]
            phi = np.deg2rad(r["yaw"])
            d = np.array([np.cos(phi), np.sin(phi), 0.0])
            n = abs(normal[:, ij] @ d)
            gap = (jaw[:, ij[1], :3] - jaw[:, ij[0], :3]) @ d - 0.008
            k = round(0.55 * hz)
            pre = (t >= 0.40 - 1e-6) & (t <= 0.55 + 1e-6)
            drop = (com[k, 2] - com[:, 2]) * 1000
            # Follow a body-fixed reference at the initial jaw midpoint. This is not pure slip.
            midpoint = jaw[k, ij, :3].astype(float).mean(axis=0)
            local = rot[k].inv().apply(midpoint - x[k])
            point_drop = 1000 * (midpoint[2] - (x[-1] + rot[-1].apply(local))[2])
            b.update(
                turn_deg=np.rad2deg((rot[-1] * rot[k].inv()).magnitude()),
                point_drop_mm=point_drop,
                rotation_drop_mm=drop[-1] - point_drop,
            )
            b.update(
                F=r["F"],
                speed=r["speed"],
                yaw=r["yaw"],
                y=r["y"],
                z=r["z"],
                L_N=n[pre, 0].mean(),
                R_N=n[pre, 1].mean(),
                peak_N=n[: k + 1].max(),
                gap_mm=gap[k] * 1000,
                pre_drift_mm=1000 * np.linalg.norm(com[k] - com[0]),
                drop100_mm=drop[round(0.65 * hz)],
                drop_mm=drop[-1],
                max_turn=theta.max(),
                end_N=n[-round(0.1 * hz) :].mean(),
            )
        if r["body"] in meta["assets"]:
            assert abs(params["body_masses"][idx, 0] - 0.100) < 1e-6
            offsets = params["body_contact_offsets"][idx]
            b.update(
                offset_max_mm=1000 * float(offsets.max()),
                offset_min_mm=1000 * float(offsets[offsets > 0].min()),
            )
            B = np.array(meta["bases"][model])
            c, H = inertia((meshes[model] + meta["offsets"][model]) @ B.T)
            b.update(
                com_err_mm=1000 * np.linalg.norm(params["body_coms"][idx, :3] - c),
                inertia_pct=100
                * np.linalg.norm(params["body_inertias"][idx].reshape(3, 3) - H)
                / np.linalg.norm(H),
            )
        results.append(
            {k: round(float(v), 6) if isinstance(v, (float, np.floating)) else v for k, v in b.items()}
        )
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+")
    parser.add_argument("--csv", type=Path, required=True)
    args = parser.parse_args()
    rows = [row for folder in args.folders for row in analyze(folder)]
    with args.csv.open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=dict.fromkeys(k for row in rows for k in row), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} trials written to {args.csv}")
    for row in rows:
        if row["label"] == "open0":
            print(row["run"], row["model"], "center probe early (mm)", row.get("early_mm", "no hit"))
        if row["label"] == "void":
            print(row["run"], row["model"], "jaw reaction (N)", row["L_N"], row["R_N"])


if __name__ == "__main__":
    main()
