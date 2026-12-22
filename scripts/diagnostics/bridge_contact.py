"""Paired PhysX checks for the toy blocks, independent of the robot and task code."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
src = ROOT / "packages/simulator/assets/scenes/living_room/objects"


def run(hz, reverse, narrow, output):
    dt = 1 / hz
    import isaaclab.sim as sim
    import numpy as np
    import omni.usd
    import torch
    from pxr import Gf, Sdf, Usd
    from pxr import PhysxSchema as Px
    from pxr import UsdGeom as Ge
    from pxr import UsdPhysics as Ph
    from scipy.spatial.transform import Rotation as Rot

    config = sim.SimulationCfg(dt=dt, device="cuda:0", gravity=(0.0, 0.0, -9.81))
    config.physx.bounce_threshold_velocity = 0.01
    config.physx.friction_correlation_distance = 0.00625
    ctx = sim.SimulationContext(config)
    stage = omni.usd.get_context().get_stage()
    Ge.Xform.Define(stage, "/World")
    files = dict(
        hull="Bridge/Bridge.usd",
        eight="Bridge/BridgeCompound.usda",
        blue="Cylinder/Cylinder.usd",
        red="Triangle/Triangle.usd",
        box="Storage_Box/storage_box.usd",
    )
    identity = np.eye(3)
    X, Y, Z = identity

    def rot(axis, deg):
        return Rot.from_euler(axis, deg, degrees=True).as_matrix()

    def quat(Q):
        return np.roll(Rot.from_matrix(Q).as_quat(), 1).tolist()

    verts = {}
    tris = {}
    bases = {}
    offsets = {}
    dims = {}
    for name, f in files.items():
        u = Usd.Stage.Open(str(src / f))
        root = u.GetDefaultPrim()
        root.GetAttribute("xformOp:orient").Set(
            Gf.Quatf(1.0) if name not in ("hull", "eight") else Gf.Quatd(1.0)
        )
        mesh = next(
            p for p in u.Traverse() if p.IsA(Ge.Mesh) and (name != "eight" or p.GetName() == "bridge")
        )
        m = Ge.Mesh(mesh)
        v = np.array(m.GetPointsAttr().Get(), float)
        v = (np.c_[v, np.ones(len(v))] @ np.array(m.ComputeLocalToWorldTransform(0)))[:, :3]
        if name in ("hull", "eight"):
            y = v[78] - v[39]
            y[2] = 0
            y /= np.linalg.norm(y)
            B = np.array([np.cross(y, Z), y, Z]).T
        else:
            B = identity
        bases[name] = B
        w = v @ B
        dims[name] = w.max(0) - w.min(0)
        offsets[name] = (w.max(0) + w.min(0)) / 2 if name != "box" else np.zeros(3)
        verts[name] = w - offsets[name]
        ids = list(m.GetFaceVertexIndicesAttr().Get())
        faces = []
        j = 0
        for n in m.GetFaceVertexCountsAttr().Get():
            faces.extend([[ids[j], ids[j + i], ids[j + i + 1]] for i in range(1, n - 1)])
            j += n
        tris[name] = verts[name][faces]
        del u
    np.savez(output / "meshes.npz", **tris)
    print("DIMS", dims)
    trials = []
    counts = {}
    initial = {}
    loads = {}
    jaws = {}
    info = {}

    def cell(test, model, **kwargs):
        i = len(trials)
        org = np.array([2.0 * (i % 12 - 6), 2.0 * (i // 12 - 5), 0.5])
        row = dict(test=test, model=model, org=org, **kwargs)
        trials.append(row)
        return row, org

    def new(prefix):
        counts[prefix] = counts.get(prefix, 0) + 1
        return "/World/" + prefix + str(counts[prefix]).zfill(4)

    def rigid(p, mass, fixed=False):
        ph = Ph.RigidBodyAPI.Apply(p)
        ph.CreateRigidBodyEnabledAttr(True)
        ph.CreateKinematicEnabledAttr(fixed)
        Ph.MassAPI.Apply(p).CreateMassAttr(mass)
        px = Px.PhysxRigidBodyAPI.Apply(p)
        px.CreateDisableGravityAttr(True)
        if p.HasAuthoredReferences():
            return
        px.CreateLinearDampingAttr(0.0)
        px.CreateAngularDampingAttr(0.0)
        px.CreateSleepThresholdAttr(0.0)
        px.CreateSolverPositionIterationCountAttr(16)
        px.CreateSolverVelocityIterationCountAttr(4)

    def collision(p):
        px = Px.PhysxCollisionAPI.Apply(p)
        px.CreateContactOffsetAttr(0.0002)
        px.CreateRestOffsetAttr(0.0)

    def asset(name, c, Q=identity, fixed=False):
        path = new("K" if fixed else "D")
        p = stage.DefinePrim(path)
        p.GetReferences().AddReference((src / files[name]).as_posix())
        p.GetAttribute("xformOp:translate").Set(Gf.Vec3d(*(c - Q @ offsets[name]).tolist()))
        q = quat(Q @ bases[name].T)
        p.GetAttribute("xformOp:orient").Set((Gf.Quatd if name in ("hull", "eight") else Gf.Quatf)(*q))
        rigid(p, 0.1, fixed)
        for sub in Usd.PrimRange(p):
            if not sub.HasAPI(Ph.CollisionAPI):
                continue
            if narrow and name == "eight":
                Px.PhysxCollisionAPI.Apply(sub).CreateContactOffsetAttr(0.0002)
        info[path] = name
        return path

    def shape(c, size, Q=identity, mass=0.1, prefix="D"):
        path = new(prefix)
        if np.isscalar(size):
            g = Ge.Sphere.Define(stage, path)
            g.CreateRadiusAttr(size)
        else:
            g = Ge.Cube.Define(stage, path)
            g.CreateSizeAttr(1.0)
        g.AddTranslateOp().Set(Gf.Vec3d(*c.tolist()))
        g.AddOrientOp().Set(Gf.Quatf(*quat(Q)))
        if not np.isscalar(size):
            g.AddScaleOp().Set(Gf.Vec3f(*size))
        p = g.GetPrim()
        Ph.CollisionAPI.Apply(p)
        collision(p)
        if mass:
            rigid(p, mass)
        if prefix == "J":
            Px.PhysxContactReportAPI.Apply(p).CreateThresholdAttr(0.0)
        return path

    def probe(name, label, start, d):
        radius = 0.0015
        row, o = cell("probe", name, label=label, start=start, axis=d, radius=radius)
        asset(name, o, fixed=True)
        row["body"] = shape(o + start, radius, mass=0.002)
        initial[row["body"]] = d * (0.04 if label == "through" else 0.03)

    # +X faces the opening. Y is the thickness axis and Z spans the two legs.
    green = ("eight", "hull") if reverse else ("hull", "eight")
    for name in green:
        for z in (-25, -12, -8, 0, 8, 12, 25):
            probe(name, "open" + str(z), 0.026 * X + z * 0.001 * Z, -X)
        for y in (-10, 10):
            probe(name, "across" + str(y), 0.026 * X + y * 0.001 * Y, -X)
        probe(name, "back", -0.026 * X, X)
        probe(name, "leg", 0.010 * X + 0.026 * Y + 0.024 * Z, -Y)
        probe(name, "spine", -0.010 * X + 0.026 * Y, -Y)
        probe(name, "through", 0.010 * X + 0.026 * Y, -Y)
    probe("blue", "radial", 0.026 * X, -X)
    probe("blue", "end", 0.044 * Y, -Y)
    probe("red", "flat", -0.008 * X + 0.008 * Y + 0.026 * Z, -Z)
    probe("red", "slope", 0.012 * (X - Y), (Y - X) / np.sqrt(2))
    for label, d, start in [
        ("left", -X, -0.120 * X),
        ("right", X, 0.120 * X),
        ("near", -Y, -0.075 * Y),
        ("far", Y, 0.075 * Y),
        ("floor", -Z, -0.02 * Z),
    ]:
        probe("box", label, start + 0.04 * Z, d)

    def weight(row, start, mass=0.1):
        loads[row["body"]] = (start, mass)

    for name in green:
        for label, size in [("sphere", 0.005), ("bar", (0.008, 0.026, 0.008))]:
            row, o = cell("groove", name, label=label)
            asset(name, o, rot("y", -90), True)
            row["body"] = shape(o + 0.027 * Z, size, mass=0.01)
            weight(row, 0.55, 0.01)
        for mm in (0, 26):
            row, o = cell("stack", name, label=str(mm))
            asset(name, o, rot("y", 90), True)
            row["body"] = shape(o + 0.032 * Z + mm * 0.001 * Y, (0.020,) * 3)
            weight(row, 0.55)
    row, o = cell("floor", "box", label="cube")
    asset("box", o, fixed=True)
    row["body"] = shape(o + 0.04 * Z, (0.02,) * 3)
    weight(row, 0.55)
    # Ramp loads start at 1 s, leaving 0.4 s for the sliding test.
    for name, Q in [
        ("cube", identity),
        (green[0], rot("y", 90)),
        (green[1], rot("y", 90)),
        ("blue", rot("x", 90)),
        ("red", identity),
    ]:
        for angle in (10, 20, 25, 26, 27, 30, 35):
            R = rot("y", angle)
            row, o = cell("ramp", name, angle=angle, axis=R @ X)
            shape(o - 0.01 * (R @ Z), (0.72, 0.2, 0.02), R, None, "P")
            h = 0.02 if name == "cube" else -np.min(verts[name] @ Q.T @ Z)
            c = o + (h + 0.00001) * (R @ Z)
            row["body"] = shape(c, (0.04,) * 3, R) if name == "cube" else asset(name, c, R @ Q)
            weight(row, 1.0)

    # Each jaw moves on a prismatic rail. Only the test object receives the delayed weight.
    def clamp(name, label, y, z, F=2.0, speed=0.04, yaw=0):
        row, o = cell("clamp", name, label=label, y=y, z=z, F=F, speed=speed, yaw=yaw, pads=[])
        Q = np.array([Y, X, -Z]).T
        width = dims["hull"][1]
        row["body"] = shape(o, (width,) * 3) if name == "cube" else asset(name, o, Q)
        weight(row, 0.55)
        R = rot("z", yaw)
        for sign in (-1, 1):
            center = o + y * 0.001 * Y + z * 0.001 * Z + sign * (width / 2 + 0.004 + 0.006) * (R @ X)
            pad = shape(center, (0.008, 0.006, 0.008), R, 0.1, "J")
            row["pads"].append(pad)
            joint = Ph.PrismaticJoint.Define(stage, new("L"))
            joint.CreateBody1Rel().SetTargets([Sdf.Path(pad)])
            joint.CreateLocalPos0Attr(Gf.Vec3f(*center.tolist()))
            joint.CreateLocalRot0Attr(Gf.Quatf(*quat(R)))
            joint.CreateLocalPos1Attr(Gf.Vec3f(0.0))
            joint.CreateLocalRot1Attr(Gf.Quatf(1.0))
            joint.CreateAxisAttr("X")
            joint.CreateLowerLimitAttr(-0.014)
            joint.CreateUpperLimitAttr(0.014)
            joint.CreateExcludeFromArticulationAttr(True)
            jaws[pad] = (-sign * (R @ X), F, speed)

    for F in (0.5, 0.8, 0.95, 1.0, 1.1, 1.5, 2.0, 3.0):
        clamp("cube", "cal", 0, 0, F)
    for name in green:
        for label, y, z in [
            ("void", 10, 0),
            ("spine", -9, 0),
            ("top", 10, 24),
            ("bottom", 10, -24),
            ("center", 0, 0),
        ]:
            clamp(name, label, y, z)
        for F in (0.5, 1.0, 1.5, 3.0):
            clamp(name, "spine", -9, 0, F)
        for speed in (0.02, 0.08):
            clamp(name, "spine", -9, 0, speed=speed)
        for yaw in (-5, 5):
            clamp(name, "spine", -9, 0, yaw=yaw)
    for name in green:
        for h in (6, 10, 15, 20, 25, 27):
            if h == 27:
                continue
            if name == "hull" and h < 25:
                continue
            row, o = cell("groove", name, label="drop" + str(h))
            asset(name, o, rot("y", -90), True)
            row["body"] = shape(o + h * 0.001 * Z, 0.005, mass=0.01)
            weight(row, 0.55, 0.01)
    for name in (*green, "red", "blue", "box"):
        row, o = cell("rest", name, label="plate")
        shape(o - 0.010 * Z, (0.55, 0.55, 0.02), identity, None, "P")
        Q = rot("y", 90) if name in green else rot("x", 90) if name == "blue" else identity
        row["body"] = asset(name, o + (0.001 - np.min(verts[name] @ Q.T @ Z)) * Z, Q)
        weight(row, 0.55)
    # Independent gravity control. Repeat the same releases above a solid plate.
    for name in ["eight", "plate"]:
        for h in [6, 10, 15, 20, 25, 27]:
            row, o = cell("gravity", name, label=str(h))
            if name == "eight":
                asset(name, o, rot("y", -90), True)
            else:
                shape(o - 0.010 * Z, (0.25, 0.25, 0.02), identity, None, "P")
            row["body"] = shape(o + h * 0.001 * Z, 0.005, mass=0.01)
            Px.PhysxRigidBodyAPI(stage.GetPrimAtPath(row["body"])).GetDisableGravityAttr().Set(False)
    print("SCENE", counts, len(trials), flush=True)
    ctx.reset()
    simview = ctx.physics_sim_view
    view = simview.create_rigid_body_view("/World/D*")
    jv = simview.create_rigid_body_view("/World/J*")
    contacts = simview.create_rigid_contact_view("/World/J*")
    print("VIEWS", view.count, jv.count, contacts.sensor_count)
    assert view.count == len(trials) and jv.count == contacts.sensor_count == len(jaws)
    paths = list(view.prim_paths)
    jp = list(jv.prim_paths)
    dev = "cuda:0"

    def ids(n):
        return torch.arange(n, dtype=torch.int32, device=dev)

    def tensor(x):
        return torch.as_tensor(np.array(x), device=dev, dtype=torch.float32)

    def arr(x):
        return x.detach().cpu().numpy().copy()

    meta = dict(
        narrow=narrow,
        swapped=reverse,
        hz=hz,
        trials=trials,
        objects=paths,
        pads=jp,
        assets=info,
        files={k: hashlib.sha256((src / f).read_bytes()).hexdigest() for k, f in files.items()},
        offsets=offsets,
        bases=bases,
        dims=dims,
    )
    (output / "scene.json").write_text(json.dumps(meta, default=lambda a: a.tolist(), indent=1))
    data = {}
    for label, v in [("body", view), ("jaw", jv)]:
        for key in ["masses", "coms", "inertias", "material_properties", "contact_offsets"]:
            data[label + "_" + key] = arr(getattr(v, "get_" + key)())
    kv = simview.create_rigid_body_view("/World/K*")
    data["fixed_paths"] = np.asarray(kv.prim_paths)
    data["fixed_contact_offsets"] = arr(kv.get_contact_offsets())
    data["fixed_material_properties"] = arr(kv.get_material_properties())
    data["fixed_masses"] = arr(kv.get_masses())
    np.savez(output / "parameters.npz", **data)
    vv = view.get_velocities().clone().zero_()
    for path, vel in initial.items():
        vv[paths.index(path), :3] = tensor(vel)
    di = ids(len(paths))
    ji = ids(len(jp))
    # Kit reset runs two physics steps. Explicitly restore the release state after warm-up.
    pose = view.get_transforms().clone()
    for row in trials:
        if row["test"] != "gravity":
            continue
        idx = paths.index(row["body"])
        pose[idx, :3] = tensor(row["org"] + 0.001 * int(row["label"]) * Z)
        pose[idx, 3:] = tensor([0, 0, 0, 1])
    view.set_transforms(pose, di)
    view.set_velocities(vv, di)
    loads_t = tensor([loads.get(p, (10.0, 0.0)) for p in paths])
    forces = torch.zeros((len(paths), 3), device=dev)
    axis = tensor([jaws[p][0] for p in jp])
    F = tensor([jaws[p][1] for p in jp])
    speed = tensor([jaws[p][2] for p in jp])
    trace = []

    def sample():
        trace.append(
            [
                arr(v)
                for v in [
                    view.get_transforms(),
                    view.get_velocities(),
                    jv.get_transforms(),
                    jv.get_velocities(),
                    contacts.get_net_contact_forces(dt=dt),
                ]
            ]
        )

    sample()
    for i in range(round(1.4 * hz)):
        t = i * dt
        forces[:, 2] = torch.where(loads_t[:, 0] <= t + 1e-6, -9.81 * loads_t[:, 1], 0.0)
        view.apply_forces(forces, di, True)
        vin = torch.sum(jv.get_velocities()[:, :3] * axis, dim=1)
        control = torch.where(t < 0.006 / speed - 1e-6, torch.clamp(0.1 * (speed - vin) / dt, -F, F), F)
        jv.apply_forces((axis * control[:, None]).contiguous(), ji, True)
        ctx.step(render=False)
        sample()
    np.savez_compressed(
        output / "trace.npz",
        **dict(zip(["pose", "vel", "jaw", "jawvel", "normal"], map(np.stack, zip(*trace)))),
    )
    print("ALL_DONE", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory for the raw PhysX buffers")
    parser.add_argument("--hz", type=int, choices=(60, 120, 240), default=60)
    parser.add_argument(
        "--swap", action="store_true", help="Swap the world positions of the two bridge variants"
    )
    parser.add_argument(
        "--narrow", action="store_true", help="Set only the eight hulls' contact offset to 0.2 mm"
    )
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    sys.argv = sys.argv[:1]
    from isaaclab.app import AppLauncher

    kit_args = "--/renderer/multiGpu/enabled=false"
    if sys.platform == "win32":
        kit_args = "--/app/vulkan=false --d3d12 " + kit_args
    app = AppLauncher(headless=True, device="cuda:0", kit_args=kit_args).app
    try:
        run(args.hz, args.swap, args.narrow, output)
    except Exception:
        # Kit can terminate the Python process immediately during shutdown.
        import traceback

        traceback.print_exc()
        raise
    finally:
        app.close(skip_cleanup=True)


if __name__ == "__main__":
    main()
