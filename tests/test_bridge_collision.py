"""Static USD checks. These do not exercise PhysX cooking or contact response."""

from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
ConvexHull = pytest.importorskip("scipy.spatial").ConvexHull
Usd = pytest.importorskip("pxr.Usd")
UsdGeom = pytest.importorskip("pxr.UsdGeom")
UsdPhysics = pytest.importorskip("pxr.UsdPhysics")

ROOT = Path(__file__).resolve().parents[1]
ASSET = ROOT / "packages/simulator/assets/scenes/living_room/objects/Bridge"


def enabled(stage):
    return [
        prim
        for prim in stage.Traverse()
        if prim.HasAPI(UsdPhysics.CollisionAPI)
        and UsdPhysics.CollisionAPI(prim).GetCollisionEnabledAttr().Get()
    ]


def vertices(prim):
    return np.asarray(UsdGeom.Mesh(prim).GetPointsAttr().Get(), dtype=float)


@pytest.fixture(scope="module")
def stages():
    return tuple(Usd.Stage.Open(str(ASSET / name)) for name in ("Bridge.usd", "BridgeCompound.usda"))


def test_override_preserves_body_and_rendered_mesh(stages):
    original, candidate = stages
    assert UsdGeom.GetStageMetersPerUnit(original) == UsdGeom.GetStageMetersPerUnit(candidate)
    assert UsdGeom.GetStageUpAxis(original) == UsdGeom.GetStageUpAxis(candidate)
    root = candidate.GetDefaultPrim()
    assert [p for p in candidate.Traverse() if p.HasAPI(UsdPhysics.RigidBodyAPI)] == [root]
    assert UsdPhysics.RigidBodyAPI(root).GetRigidBodyEnabledAttr().Get()
    assert (
        UsdPhysics.MassAPI(root).GetMassAttr().Get()
        == UsdPhysics.MassAPI(original.GetDefaultPrim()).GetMassAttr().Get()
    )
    old, new = [stage.GetPrimAtPath("/Xform/bridge") for stage in stages]
    assert enabled(original) == [old]
    assert not new.HasAPI(UsdPhysics.CollisionAPI)
    assert not new.HasAPI(UsdPhysics.MeshCollisionAPI)
    assert not new.GetAttribute("physics:collisionEnabled").Get()
    for attr in ("points", "faceVertexCounts", "faceVertexIndices", "visibility"):
        assert old.GetAttribute(attr).Get() == new.GetAttribute(attr).Get()
    assert (
        old.GetRelationship("material:binding").GetTargets()
        == new.GetRelationship("material:binding").GetTargets()
    )
    assert UsdGeom.XformCache().GetLocalToWorldTransform(
        old
    ) == UsdGeom.XformCache().GetLocalToWorldTransform(new)
    parts = enabled(candidate)
    assert len(parts) == 8
    for part in parts:
        assert part.GetParent() == root
        assert UsdGeom.Imageable(part).ComputeVisibility() == "invisible"
        assert UsdPhysics.MeshCollisionAPI(part).GetApproximationAttr().Get() == "convexHull"
        assert (
            UsdGeom.Xformable(part).GetLocalTransformation()
            == UsdGeom.Xformable(new).GetLocalTransformation()
        )


def test_no_missing_surface_or_overlapping_slabs(stages):
    original, candidate = stages
    (mesh,) = enabled(original)
    points = vertices(mesh)
    faces = np.array(UsdGeom.Mesh(mesh).GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
    a, b, c = points[faces].transpose(1, 0, 2)
    volume = abs((a * np.cross(b, c)).sum()) / 6
    parts = [ConvexHull(vertices(p)) for p in enabled(candidate)]
    assert ConvexHull(points).volume / volume == pytest.approx(1.23863, abs=1e-5)
    assert sum(h.volume for h in parts) / volume == pytest.approx(1, abs=0.001)

    # There must be a separating face between every pair, including the oblique cut.
    def separated(first, second):
        planes = first.equations
        distances = second.points @ planes[:, :3].T + planes[:, 3]
        return distances.min(axis=0).max() >= -2e-6

    for i, first in enumerate(parts):
        for second in parts[i + 1 :]:
            assert separated(first, second) or separated(second, first)

    # Sample all original vertices, edges and triangle interiors in mesh-local units.
    for i in range(17):
        samples = np.vstack([(a * i + b * j + c * (16 - i - j)) / 16 for j in range(17 - i)])
        assert covered(samples, parts).all()


def covered(points, hulls):
    return np.any(
        [np.all(points @ h.equations[:, :3].T + h.equations[:, 3] <= 2e-6, axis=1) for h in hulls], axis=0
    )


def test_grip_faces_have_no_internal_seams(stages):
    # Both long flat faces around the spine must belong to ONE hull across the grasp height.
    u = np.array([0.9484, 0.3172, 0.0])
    v = np.array([-0.3172, 0.9484, 0.0])
    probes = np.array(
        [
            x * u + y * v + [0, 0, z]
            for x in (0.0, 0.1)
            for y in (-0.264, 0.285)
            for z in np.linspace(-0.38, 0.43, 40)
        ]
    )
    hulls = [ConvexHull(vertices(p)) for p in enabled(stages[1])]
    assert sum(covered(probes, [h]).all() for h in hulls) == 1
    assert sum(covered(probes, [h]).any() for h in hulls) == 1


def test_groove_is_empty_and_both_legs_and_spine_are_solid(stages):
    # Mesh-local probes along the opening direction, at the mid-plane of the extrusion.
    probes = np.array([[0.37, 0.124, 0.02], [0.37, 0.124, -0.34], [0.37, 0.124, 0.34], [0.095, 0.032, 0.02]])

    def occupied(stage):
        masks = []
        for prim in enabled(stage):
            planes = ConvexHull(vertices(prim)).equations
            masks.append((probes @ planes[:, :3].T + planes[:, 3] <= 0).all(axis=1))
        return np.any(masks, axis=0).tolist()

    assert occupied(stages[0]) == [True, True, True, True]
    assert occupied(stages[1]) == [False, True, True, True]


def test_spherical_probe_reference():
    from scripts.diagnostics.measure_bridge_contact import sweep

    triangle = np.array([[[0, 0, 0], [2, 0, 0], [0, 2, 0]]], dtype=float)
    direction = np.array([0.0, 0.0, -1.0])
    # Radius 0.5. At a lateral offset of 0.3, the sphere first touches 0.4 above the plane.
    for x, y, travel in [(0.5, 0.5, 0.5), (0.5, -0.3, 0.6), (-0.18, -0.24, 0.6)]:
        assert sweep(triangle, np.array([x, y, 1.0]), direction, 0.5) == pytest.approx(travel)
    assert np.isinf(sweep(triangle, np.array([-1.0, 0.0, 1.0]), direction, 0.5))


def test_uniform_mass_reference_is_translation_invariant():
    from scripts.diagnostics.measure_bridge_contact import inertia

    # Right tetrahedron bounded by the coordinate planes and x + y + z = 1.
    vertices = np.vstack((np.zeros(3), np.eye(3)))
    faces = [[1, 2, 3], [0, 2, 1], [0, 1, 3], [0, 3, 2]]
    shift = np.array([1.0, -2.0, 0.5])
    center, tensor = inertia(vertices[faces] + shift)
    np.testing.assert_allclose(center, shift + 0.25)
    np.testing.assert_allclose(tensor, 0.1 * (np.ones((3, 3)) + 5 * np.eye(3)) / 80)
