"""T018. Hold paired reset poses and probe rear-wall contact with all Franka links."""

import math

import numpy as np

if __package__:
    from . import toy_blocks_control_alignment as control
else:
    import toy_blocks_control_alignment as control


def cases(steps, sweep):
    if steps < 1 or sweep < 2:
        raise ValueError("Need a hold window and a complete sweep")
    for label, j1, j2 in (("official", 0, -45), ("candidate", 0, -35),
                          ("left", -17, -35), ("right", 17, -35), ("sweep", -17, -35)):
        q = np.tile(np.deg2rad([j1, j2, 0, -135, 0, 90, 45]), (steps + 1, 1))
        if label == "sweep":
            turn = np.tile(q[0], (sweep, 1))
            turn[:, 0] = -math.radians(17) * np.cos(np.linspace(0, np.pi, sweep + 1)[1:])
            q = np.vstack((q, turn, np.tile(turn[-1], (steps, 1))))
        yield label, np.column_stack((q, np.ones(len(q)))).astype(np.float32)


def profile_gap(points, edges, surfaces):
    """Minimum signed Y gap to the Issue 19 piecewise wall profile, in metres."""
    y, z = points[:, 1], points[:, 2]
    gap = (y - np.where(z < .750, surfaces[0], np.where(z <= .805, surfaces[1], surfaces[2]))).min()
    for h in (.750, .805):
        i, j = edges.T
        cross = (z[i] - h) * (z[j] - h) < 0
        i, j = i[cross], j[cross]
        if len(i):
            gap = min(gap, (y[i] + (y[j] - y[i]) * (h - z[i]) / (z[j] - z[i])).min() - surfaces[1])
    return float(gap)


def geometry(robot, origin):
    import omni.physx
    import omni.usd
    from pxr import PhysicsSchemaTools, Usd, UsdGeom, UsdPhysics, UsdUtils
    from scipy.spatial import ConvexHull

    stage = omni.usd.get_context().get_stage()
    xf = UsdGeom.XformCache(Usd.TimeCode.Default())
    meshes, walls = {}, {}
    for prim in Usd.PrimRange.Stage(stage, Usd.TraverseInstanceProxies()):
        path = str(prim.GetPath())
        if not prim.HasAPI(UsdPhysics.CollisionAPI) or not prim.GetAttribute("physics:collisionEnabled").Get():
            continue
        if "/Assembly523/" in path and any(x in path for x in ("/New46/", "/New47/", "/New_048/")):
            walls[path] = prim
        if "/Robot/panda_" not in path:
            continue
        link = path.split("/Robot/")[1].split("/")[0]
        if link not in robot.body_names:
            continue
        body = stage.GetPrimAtPath(path.split("/Robot/")[0] + "/Robot/" + link)
        matrix = np.array(xf.GetLocalToWorldTransform(prim) * xf.GetLocalToWorldTransform(body).GetInverse())
        vertices = []
        def cooked(result, convexes):
            vertices.extend(list(v) for c in convexes for v in c.vertices)

        omni.physx.get_physx_cooking_interface().request_convex_collision_representation(
            stage_id=UsdUtils.StageCache.Get().GetId(stage).ToLongInt(),
            collision_prim_id=PhysicsSchemaTools.sdfPathToInt(path), run_asynchronously=False, on_result=cooked)
        if not vertices or link in meshes:
            raise RuntimeError(f"Unexpected collision mesh: {path}")
        points = (np.c_[vertices, np.ones(len(vertices))] @ matrix)[:, :3]
        faces = ConvexHull(points).simplices
        meshes[link] = points, faces[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2)
    if len(walls) != 3 or set(meshes) != set(robot.body_names):
        raise RuntimeError(f"Incomplete wall or arm geometry: {list(walls)}, {list(meshes)}")

    # Intersect local -Y rays with the loaded collision meshes at the T005 heights.
    surfaces = np.full(3, -np.inf)
    for prim in walls.values():
        mesh = UsdGeom.Mesh(prim)
        pts = np.asarray(mesh.GetPointsAttr().Get())
        xyz = (np.c_[pts, np.ones(len(pts))] @ np.array(xf.GetLocalToWorldTransform(prim)))[:, :3] - origin
        offsets = np.cumsum(np.asarray(mesh.GetFaceVertexCountsAttr().Get()))
        for face in np.split(np.asarray(mesh.GetFaceVertexIndicesAttr().Get()), offsets[:-1]):
            for k in range(1, len(face) - 1):
                tri = xyz[face[[0, k, k + 1]]]
                matrix = np.vstack((tri[:, 0], tri[:, 2], np.ones(3)))
                if abs(np.linalg.det(matrix)) < 1e-12:
                    continue
                weights = np.linalg.solve(matrix, [[3.3] * 3, [.28, .78, .90], [1.] * 3])
                y = tri[:, 1] @ weights
                valid = (weights.min(axis=0) >= -1e-7) & (y < .35)
                surfaces[valid] = np.maximum(surfaces[valid], y[valid])
    if not np.isfinite(surfaces).all():
        raise RuntimeError(f"Missing wall samples: {surfaces}")
    return sorted(walls), surfaces, meshes


def summarize(meta):
    """Flag failed controls without inventing a stability tolerance or a release gate."""
    records = meta["cases"]
    positives = [r["first_contact"] for r in records if r["case"].startswith("official_")]
    meta["positive_control_detected"] = bool(positives) and all(
        hit and hit["normal_y_N"] > 0 for hit in positives)
    meta["contact_cases"] = [r["case"] for r in records if r["first_contact"]]
    expected = [f"{name}_{i}" for i in range(len(positives)) for name, _ in cases(meta["steps"], meta["sweep_steps"])]
    if (not meta["positive_control_detected"] or len(positives) < 2
            or [r["case"] for r in records] != expected
            or meta["filter_counts"] != [3] * len(meta["links"])
            or any(r["initial"] != records[0]["initial"] or r["reset"] != meta["initialized"]
                   or any(r[c]["std"] <= 0 or r[c]["shape"] != [480, 640, 3] for c in ("front", "wrist"))
                   for r in records)):
        meta["status"] = "incomplete"


def measure(env, robot, args, meta, emit):
    import torch
    from scipy.spatial.transform import Rotation

    origin = env.scene.env_origins[0].cpu().numpy()
    walls, surfaces, meshes = geometry(robot, origin)
    sensors = [env.sim.physics_sim_view.create_rigid_contact_view(
        "/World/envs/env_0/Robot/" + name, filter_patterns=walls) for name in robot.body_names]
    meta.update(walls=walls, wall_y_m=surfaces.tolist(), cases=[], steps=args.steps, sweep_steps=args.sweep_steps,
                filter_counts=[v.filter_count for v in sensors])
    if any(v.sensor_count != 1 for v in sensors):
        raise RuntimeError("Incomplete link contact views")
    for repeat in range(args.repeats):
        for name, seq in cases(args.steps, args.sweep_steps):
            target = torch.as_tensor(seq, device=env.device)
            robot.data.default_joint_pos[0, :7] = target[0, :7]
            obs, _ = env.reset(seed=args.seed)
            tag = f"{name}_{repeat}"
            state = control.snapshot(env)
            base = state["robot"]
            rec = dict(case=tag, initial=state, reset=control.params(robot),
                       wall_distance_m=(base[1] - surfaces).tolist(), profile_gap_m={}, first_contact=None)
            for camera in ("front", "wrist"):
                rgb = obs["policy"][camera][0].cpu().numpy()
                np.save(args.out / f"{tag}_{camera}.npy", rgb)
                rec[camera] = dict(shape=list(rgb.shape), std=float(rgb.std()))
            poses = robot.data.body_link_pose_w[0].cpu().numpy()
            for link, pose in zip(robot.body_names, poses, strict=True):
                points, edges = meshes[link]
                xyz = Rotation.from_quat(np.roll(pose[3:], -1)).apply(points) + pose[:3] - origin
                rec["profile_gap_m"][link] = profile_gap(xyz, edges, surfaces)
            emit(dict(case=tag, **control.sample(robot, 0, seq[0])))
            peaks = np.zeros((2, 7))
            for i in range(1, len(seq)):
                _, _, done, timeout, _ = env.step(target[i:i + 1].clone())
                if done.any() or timeout.any():
                    raise RuntimeError(f"Early reset at {tag}/{i}")
                row = control.sample(robot, i, seq[i])
                peaks = np.maximum(peaks, np.abs([row["error"], row["dq"][:7]]))
                net = torch.cat([v.get_net_contact_forces(dt=env.physics_dt).reshape(1, 3) for v in sensors])
                forces = None
                if all(v.filter_count == len(walls) for v in sensors):
                    forces = torch.stack([v.get_contact_force_matrix(dt=env.physics_dt).reshape(3, 3)
                                          for v in sensors]).cpu().numpy()
                    hits = np.argwhere(np.linalg.norm(forces, axis=-1) > 0)
                    if len(hits) and rec["first_contact"] is None:
                        a, b = hits[0]
                        rec["first_contact"] = dict(step=i, link=robot.body_names[a], wall=walls[b],
                                                    normal_y_N=float(forces[a, b, 1]))
                emit(dict(case=tag, net_N=net.tolist(), wall_N=None if forces is None else forces.tolist(), **row))
            rec.update(max_abs_error=peaks[0].tolist(), max_abs_velocity=peaks[1].tolist())
            meta["cases"].append(rec)
            print(tag, rec["first_contact"], flush=True)
            control.write(args.out / "partial.json", meta)
    summarize(meta)


if __name__ == "__main__":
    p = control.parser()
    p.add_argument("--repeats", type=int, default=2)
    p.add_argument("--sweep-steps", type=int, default=120)
    args = p.parse_args()
    if args.repeats < 1 or not args.enable_cameras:
        p.error("Need --enable_cameras and at least one repeat")
    control.launch(args, measure)
