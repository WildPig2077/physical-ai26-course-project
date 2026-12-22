"""Rebuild the opt-in bridge collider with numpy, scipy and usd-core (no Kit)."""

import hashlib
from pathlib import Path

import numpy as np
from pxr import Sdf, Usd, UsdGeom, UsdPhysics
from scipy.spatial import ConvexHull

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "packages/simulator/assets/scenes/living_room/objects/Bridge/Bridge.usd"
# Local Z levels at the arch corners. Review the indices if the source changes.
SOURCE_SHA256 = "a653965d24402e6b7a4f895f342c48459274e7c95a1f5396325f7fa6e6b0648b"
ARCH_CORNERS = [51, 49, 41, 39, 37, 35, 3]


def simplify(points):
    # Start with a tetrahedron, then add the worst uncovered point.
    a = points[points[:, 0].argmin()]
    b = points[points[:, 0].argmax()]
    c = points[np.linalg.norm(np.cross(points - a, b - a), axis=1).argmax()]
    d = points[np.abs((points - a) @ np.cross(b - a, c - a)).argmax()]
    vertices = [a, b, c, d]
    while True:
        hull = ConvexHull(vertices)
        distances = points @ hull.equations[:, :3].T + hull.equations[:, 3]
        outside = distances.max(axis=1)
        if outside.max() <= 1e-6:
            return hull
        vertices.append(points[outside.argmax()])


def clip(triangles, normal, offset):
    """Keep the side normal·p <= offset, including edge crossings on the cut."""
    result = []
    for poly in triangles:
        d = poly @ normal - offset
        if d.min() > 0:
            continue
        if d.max() <= 0:
            result.append(poly)
            continue
        clipped = []
        for i, point in enumerate(poly):
            if (d[i - 1] > 0) != (d[i] > 0):
                t = d[i - 1] / (d[i - 1] - d[i])
                clipped.append(poly[i - 1] + t * (point - poly[i - 1]))
            if d[i] <= 0:
                clipped.append(point)
        result.append(np.array(clipped))
    return result


def slabs(mesh):
    points = np.array(mesh.GetPointsAttr().Get(), dtype=float)
    faces = np.array(mesh.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
    triangles = points[faces]
    # Continue one flat facet of the arch through the body. This leaves a single
    # uninterrupted convex spine on both finger pads, including the bevels.
    center, upper = points[[39, 37]]
    normal = np.cross(upper - center, points[78] - center)
    if normal[0] < 0:
        normal = -normal
    normal /= np.linalg.norm(normal)
    offset = max(points[[39, 37, 78, 79]] @ normal)
    yield simplify(np.vstack(clip(triangles, normal, offset)))
    tips = clip(triangles, -normal, -offset)
    z_axis = np.array([0.0, 0.0, 1.0])
    levels = [points[:, 2].min(), *points[ARCH_CORNERS, 2], points[:, 2].max()]
    for lo, hi in zip(levels, levels[1:]):
        if lo == center[2] and hi == upper[2]:
            continue
        band = clip(clip(tips, -z_axis, -lo), z_axis, hi)
        yield simplify(np.vstack(band))


def add_collider(stage, index, hull):
    faces = hull.simplices.copy()
    a, b, c = hull.points[faces].transpose(1, 0, 2)
    inward = (np.cross(b - a, c - a) * hull.equations[:, :3]).sum(axis=1) < 0
    faces[inward] = faces[inward, ::-1]
    indices, remapped = np.unique(faces.ravel(), return_inverse=True)
    mesh = UsdGeom.Mesh.Define(stage, f"/Xform/collider_{index}")
    mesh.CreatePointsAttr(hull.points[indices].tolist())
    mesh.CreateFaceVertexCountsAttr([3] * len(faces))
    mesh.CreateFaceVertexIndicesAttr(remapped.tolist())
    mesh.CreateExtentAttr(UsdGeom.Mesh.ComputeExtent(mesh.GetPointsAttr().Get()))
    mesh.CreateSubdivisionSchemeAttr("none")
    mesh.CreateVisibilityAttr("invisible")
    mesh.CreatePurposeAttr("guide")
    UsdPhysics.CollisionAPI.Apply(mesh.GetPrim()).CreateCollisionEnabledAttr(True)
    UsdPhysics.MeshCollisionAPI.Apply(mesh.GetPrim()).CreateApproximationAttr("convexHull")


def main():
    if hashlib.sha256(SOURCE.read_bytes()).hexdigest() != SOURCE_SHA256:
        raise ValueError("Bridge.usd changed. Check arch vertices and transforms before rebuilding.")
    source = Usd.Stage.Open(str(SOURCE))
    stage = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageMetersPerUnit(stage, UsdGeom.GetStageMetersPerUnit(source))
    UsdGeom.SetStageUpAxis(stage, UsdGeom.GetStageUpAxis(source))
    root = stage.DefinePrim("/Xform", "Xform")
    stage.SetDefaultPrim(root)
    visual = UsdGeom.Mesh.Get(source, "/Xform/bridge")
    override = stage.OverridePrim("/Xform/bridge")
    # A disabled shape can still occupy a PhysX material slot. Keep the
    # original mesh for rendering only and exclude both inherited APIs.
    override.RemoveAPI(UsdPhysics.MeshCollisionAPI)
    override.RemoveAPI(UsdPhysics.CollisionAPI)
    UsdPhysics.CollisionAPI(override).CreateCollisionEnabledAttr(False)
    for index, hull in enumerate(slabs(visual)):
        add_collider(stage, index, hull)

    # Author the relative reference on a detached layer so resolution is relative to the output file.
    layer = Sdf.Layer.CreateAnonymous()
    layer.TransferContent(stage.GetRootLayer())
    layer.GetPrimAtPath("/Xform").referenceList.prependedItems = [Sdf.Reference("./Bridge.usd", "/Xform")]
    output = SOURCE.with_name("BridgeCompound.usda")
    output.write_bytes((layer.ExportToString().rstrip() + "\n").encode("utf-8"))


if __name__ == "__main__":
    main()
