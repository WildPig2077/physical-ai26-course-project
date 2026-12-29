"""CPU-only tests of the front-RGB student. No simulator or private dataset required."""
import json
import sys
from hashlib import sha256
from zipfile import ZipFile

import numpy as np
import pytest

from scripts.advanced import house_visual_il as student
from scripts.advanced import verify_house_visual_il as verifier


HOME = np.array([0., np.deg2rad(-34.), 0., -.75*np.pi, 0., .5*np.pi, .25*np.pi, .04, .04])


def image(green=310, red=240):
    rgb = np.full((480, 640, 3), [194, 168, 127], dtype=np.uint8)
    rgb[290:311, green-15:green+16] = [10, 215, 12]
    rgb[300:321, red-14:red+15] = [189, 40, 36]
    return rgb


@pytest.fixture
def dataset():
    rng = np.random.default_rng(42)
    uv = rng.uniform([-24., -14.], [24., 14.], (22, 2, 2)) + [[310.,300.], [240.,310.]]
    y = np.empty((len(uv), 100, 8))
    y[:, :, :7] = [0., .2, .1, -2.25, 0., 2.4, 1.98]
    for c, span in [(0, slice(51,None)),(1, slice(0,51))]:
        shift = uv[:, c] - uv[:, c].mean(0)
        y[:, span, 0] += shift[:, None, 0]*.0035
        y[:, span, 1] += shift[:, None, 1]*.0040
    y[:, :, 7] = 1.
    y[:, 30:72, 7] = -1.
    return uv, y


def test_color_coordinates_and_isolated_speckles():
    frame = image()
    frame[333, 145] = [240, 23, 31]
    frame[255, 397] = [18, 208, 18]
    np.testing.assert_allclose(student.features(frame), [[310., 300.], [240., 310.]], atol=1e-6)


@pytest.mark.parametrize("bad", [np.zeros((480,640,3), np.uint8), np.zeros((480,640,3)),
                                 np.zeros((3,480,640),np.uint8)])
def test_invalid_start_image_rejected(bad):
    with pytest.raises(ValueError):
        student.features(bad)


def test_inverse_and_jacobian():
    q = np.array([HOME[:7], [.1, .24, -.12, -2., .14, 2.39, 2.18]])
    p, R, J = student.forward(q, jacobian=True)
    np.testing.assert_allclose(R @ R.swapaxes(1,2), np.tile(np.eye(3),(2,1,1)), atol=1e-12)
    for j in range(7):
        step = np.eye(7)[j]*1e-6
        p1, R1 = student.forward(q+step)
        p0, R0 = student.forward(q-step)
        derivative = (R1-R0) @ R.swapaxes(1,2) / 2e-6
        np.testing.assert_allclose(J[:, :3, j], (p1-p0)/2e-6, atol=1e-8)
        np.testing.assert_allclose(J[:, 3:, j], derivative[:, [2,0,1], [1,2,0]], atol=1e-8)
    projected = student.decode(q+.07, p, R)
    p2, R2 = student.forward(projected)
    np.testing.assert_allclose(p2, p, atol=2e-6)
    np.testing.assert_allclose(R2, R, atol=2e-6)


def test_exact_perspective_recovery():
    rng = np.random.default_rng(123)
    uv = rng.uniform([220.,288.], [378.,334.], size=(32,2,2))
    expected = np.array([[.52,.006,.0006,.00191,.0025],[.49,.006,.0004,.00201,.0026]])
    xy = student.map_pixels(uv, expected)
    result = np.array([student.image_fit(uv[:,c], xy[:,c]) for c in range(2)])
    np.testing.assert_allclose(result, expected, atol=1e-10)
    np.testing.assert_allclose(student.map_pixels(uv[0],result), xy[0], atol=1e-10)


def test_train_reload_end_hold_and_reset(dataset, tmp_path):
    uv, a = dataset
    weights = student.fit(uv, a)
    np.testing.assert_array_equal(weights["events"], [30,72])
    np.testing.assert_array_equal(weights["grip"], a[0,:,7])
    np.savez_compressed(tmp_path/"model.npz", **weights)
    policy = student.VisualIL(tmp_path)
    first = policy.predict(image(), None, HOME)
    assert first.dtype == np.float32 and first.shape == (8,)
    expected = student.trajectory(student.features(image()), HOME, weights)
    np.testing.assert_array_equal(first, expected[0])
    first[:] = 0.
    np.testing.assert_array_equal(policy.commands, expected)
    for i in range(1,len(a[0])+2):
        np.testing.assert_array_equal(policy.predict(None,None,None), expected[min(i,len(a[0])-1)])
    policy.reset()
    assert policy.counter == 0 and policy.commands is None and policy.uv is None
    with pytest.raises(ValueError):
        policy.predict(image(),None,np.full(9,np.nan))
    policy.predict(image(),None,HOME)
    np.testing.assert_array_equal(policy.commands, expected)
    second = student.VisualIL(tmp_path/"model.npz")
    np.testing.assert_array_equal(second.predict(image(),None,HOME), expected[0])


def test_green_and_red_drive_distinct_events(dataset):
    uv, a = dataset
    weights = student.fit(uv, a)
    def events(frame, q):
        output = student.trajectory(student.features(frame),q,weights)
        return student.forward(output[[30,72],:7])[0]
    ref = events(image(), HOME)
    red = events(image(red=255), HOME)
    green = events(image(green=330), HOME)
    assert np.linalg.norm(red[0]-ref[0])>.005
    assert np.linalg.norm(green[1]-ref[1])>.005
    np.testing.assert_allclose(red[1], ref[1], atol=2e-6)
    np.testing.assert_allclose(green[0], ref[0], atol=2e-6)
    alternate = HOME.copy()
    alternate[2] = -.12
    np.testing.assert_allclose(events(image(),alternate), ref, atol=2e-6)
    traj = student.trajectory(student.features(image()), alternate, weights)
    assert abs(traj[0,2]-alternate[2])<.001


def test_malformed_data_rejected(dataset):
    uv, a = dataset
    with pytest.raises(ValueError):
        student.fit(uv[:-1],a)
    with pytest.raises(ValueError):
        student.fit(np.zeros_like(uv),a)
    a[:,:,7] = 1
    with pytest.raises(ValueError):
        student.fit(uv,a)


@pytest.mark.parametrize("version", [1, 2, 3, 4])
def test_cli_reproduction_and_version_guard(dataset, tmp_path, monkeypatch, version):
    uv, a = dataset
    monkeypatch.setattr(student, "read_demonstrations", lambda path: (uv, a, {"fixture": "test"}))
    directory = tmp_path / "unlabeled"
    monkeypatch.setattr(sys, "argv", ["house_visual_il.py", "--dataset", "fixture", "--out", str(directory),
                                     "--version", str(version)])
    student.main()
    path = directory / "model.npz"
    report = json.loads((directory/"training.json").read_text(encoding="utf8"))
    assert report["model_sha256"] == student._digest(path)
    assert report["version"] == version
    loaded = student.VisualIL(directory, expected_version=version)
    assert loaded.version == version
    assert ("sigma" in loaded.model) == (version >= 2)
    assert ("approach" in report) == (version >= 3)
    if version == 4:
        assert report["approach"]["added_raise_m"] == .005
        assert report["approach"]["maintain_through_row"] == 72
        assert report["approach"]["return_row"] == 99
        assert "closed_suffix" not in report["approach"]
    expected = student.fit(uv, a, version=version)
    for key, val in expected.items():
        np.testing.assert_array_equal(loaded.model[key], val)
    with pytest.raises(ValueError):
        student.VisualIL(path, expected_version=version % 4 + 1)
    with pytest.raises(FileExistsError):
        student.main()


def test_smoothing_preserves_start_gripper_and_grasp_windows(dataset, tmp_path):
    uv, a = dataset
    outputs = []
    for version in (1, 2):
        path = tmp_path / f"arbitrary-name-{3-version}.npz"
        np.savez_compressed(path, **student.fit(uv, a, version=version))
        policy = student.VisualIL(path)
        assert policy.version == version
        policy.predict(image(), None, HOME)
        outputs.append(policy.commands)
    one, two = outputs
    np.testing.assert_array_equal(one[:, 7], two[:, 7])
    np.testing.assert_array_equal(one[:19], two[:19])
    for step in (30, 72):
        np.testing.assert_array_equal(one[step-8:step+9], two[step-8:step+9])
    assert np.max(abs(one[:, :7]-two[:, :7])) > 1e-4


def test_malformed_versions_rejected(dataset, tmp_path):
    uv, a = dataset
    v1 = student.fit(uv, a, version=1)
    v2 = student.fit(uv, a, version=2)
    wrong = [
        dict(v1, version=np.array(3)), dict(v1, version=np.array(1.0)),
        dict(v2, version=np.array(4)), dict(v2, version=np.array(3), sigma=np.array(2)),
        dict(v1, version=np.array([1])), dict(v1, version=np.array(True)),
        dict(v1, sigma=np.array(4)), dict(v1, version=np.array(2)),
        dict(v2, sigma=np.array(3)), dict(v2, sigma=np.array(4.0)),
        dict(v2, reference=v2["reference"][:-1]), dict(v2, events=np.array([31, 72])),
        dict(v2, startup_end=np.array(9)), dict(v1, grip=np.zeros_like(v1["grip"])),
        dict(v2, beta=np.full((2, 5), np.nan)), dict(v1, extra=np.array(0)),
        {k:v for k,v in v1.items() if k != "version"},
    ]
    for candidate in wrong:
        np.savez_compressed(tmp_path/"model.npz", **candidate)
        with pytest.raises(ValueError):
            student.VisualIL(tmp_path)
    with pytest.raises(ValueError):
        student.fit(uv, a, version=5)


def test_version_one_remains_the_default(dataset, tmp_path, monkeypatch):
    uv, actions = dataset
    monkeypatch.setattr(student, "read_demonstrations", lambda _: (uv, actions, {}))
    monkeypatch.setattr(sys, "argv", ["house_visual_il.py", "--dataset", "test", "--out", str(tmp_path/"default")])
    student.main()
    assert student.VisualIL(tmp_path/"default").version == 1


def test_v3_quintic_approach_and_exact_closed_suffix(dataset, monkeypatch):
    uv, a = dataset
    # Model a visibly curved approach. Compare the actual IK targets and
    # the final floating-point commands, including the smoothed boundaries.
    a[:, 16:30, 1] += np.sin(np.linspace(0., np.pi, 14))*.07
    v2, v3 = [student.fit(uv, a, version=v) for v in (2, 3)]
    for key in set(v2) - {"version"}:
        np.testing.assert_array_equal(v2[key], v3[key])
    base = student.trajectory(uv[0], HOME, v2)
    calls = []
    original = student.decode

    def observe(q, p, rotations):
        calls.append((q.copy(), p.copy(), rotations.copy()))
        return original(q, p, rotations)

    monkeypatch.setattr(student, "decode", observe)
    result = student.trajectory(uv[0], HOME, v3)
    assert len(calls) == 2
    n, h = int(v3["startup_end"]), int(v3["events"][0])
    q, positions, rotations = calls[1]
    np.testing.assert_array_equal(q, v3["reference"][n+1:h])
    np.testing.assert_array_equal(positions[:, :2], calls[0][1][1:h-n, :2])
    np.testing.assert_array_equal(rotations, v3["mean_R"][n+1:h])
    t = np.arange(1, h-n)/(h-n)
    z0, z1 = v3["mean_p"][[n, h], 2]
    np.testing.assert_allclose(positions[:, 2], z0 + (z1-z0)*(10*t**3-15*t**4+6*t**5), atol=1e-12)
    np.testing.assert_array_equal(base[:, 7], result[:, 7])
    np.testing.assert_array_equal(base[h:], result[h:])
    assert np.max(abs(result[n:h]-base[n:h])) > 1e-4


def test_v3_rejects_degenerate_approach(dataset):
    uv, a = dataset
    a[:, 2:30, 7] = -1.
    with pytest.raises(ValueError, match="interior sample"):
        student.fit(uv, a, version=3)


def test_reproduction_includes_last_command_and_detects_changed_actions(dataset, tmp_path):
    uv, actions = dataset
    np.savez_compressed(tmp_path/"model.npz", **student.fit(uv, actions, version=3))
    policy = student.VisualIL(tmp_path, expected_version=3)
    snapshot = student.VisualIL(tmp_path)
    snapshot.predict(image(), None, HOME)
    expected = np.vstack((snapshot.commands, snapshot.commands[-1]))
    result = verifier.compare_commands(policy, image(), HOME, expected, snapshot)
    assert result["rows"] == len(expected) and result["exact"] and result["max_abs_error"] == 0.
    expected[-1, 2] += .0001
    with pytest.raises(ValueError, match="Reference commands"):
        verifier.compare_commands(policy, image(), HOME, expected)


def test_forged_portable_manifest_cannot_authorize_unknown_code(tmp_path):
    package = tmp_path/"portable.zip"
    data = {"v3/model.npz": b"weights", "v3/house_visual_il.py": b"raise AssertionError", "README.md": b"doc"}
    with ZipFile(package, "w") as z:
        for name, raw in data.items():
            z.writestr(name, raw)
        z.writestr("SHA256SUMS", "".join(f"{sha256(d).hexdigest()}  {k}\n" for k, d in data.items()))
    with pytest.raises(ValueError, match="Unknown frozen"):
        verifier.unpack_frozen(package, tmp_path, 3)
    assert not (tmp_path/"house_visual_il.py").exists()


def test_contact_probe_separates_table_and_known_fingertip_contacts():
    from scripts.diagnostics import house_visual_contact as contact

    n = contact.N
    names = ["panda_leftfinger", "panda_rightfinger"]
    meta = {"sensor_names": names, "target_names": ["table", "green_block", "red_block", "w0", "w1", "w2"] + names}
    pair = np.zeros((n+1, 2, 8, 3))
    pair[156, 1, 0, 2] = 25.
    pair[220:, :, 2, 0] = 3.
    patches = np.zeros((n+1, 2, 32, 8))
    patches[156, 1, 0, [0,6]] = [25., 1.]
    trace = dict(step=np.arange(n+1), episode_step=np.arange(n+1)+5, joint_pos=np.zeros((n+1, 9)),
                 joint_vel=np.zeros((n+1, 9)), action=np.zeros((n, 8)), contacts=np.zeros((n+1, 7)),
                 pair_N=pair, net_N=pair.sum(2), table_patch=patches, table_count=(patches[..., 0] > 0).sum(2))
    trace["joint_vel"][156, 6] = -2.07
    trace["contacts"][220:, 3:5] = 3.
    result = contact.inspect_approach(trace, trace, meta)
    assert result["spike_reproduced"] and result["contact_control_verified"]
    assert result["first_table_step"] == 156 and result["table_at_spike_N"] == 25.
    assert result["preclose_red_peak_N"] == result["preclose_self_peak_N"] == 0.
    assert result["table_points_disagreement_N"] == 0.
    trace["contacts"][225, 3] = 0.
    assert not contact.inspect_approach(trace, trace, meta)["contact_control_verified"]


def test_v4_only_changes_hand_z_with_quintic_entry_and_return(dataset):
    uv, a = dataset
    v3, v4 = (student.fit(uv, a, version=i) for i in (3, 4))
    for name in set(v3) - {"version"}:
        np.testing.assert_array_equal(v3[name], v4[name])
    old, new = [student.trajectory(uv[0], HOME, model) for model in (v3, v4)]
    n, close, release = 15, 30, 72
    np.testing.assert_array_equal(old[:n+1], new[:n+1])
    np.testing.assert_array_equal(old[-1], new[-1])
    np.testing.assert_array_equal(old[:, 7], new[:, 7])

    def ramp(length):
        t = np.linspace(0., 1., length+1)
        return 10*t**3 - 15*t**4 + 6*t**5

    expected = np.full(len(new), .005)
    expected[:n] = 0.
    expected[n:close+1] = .005*ramp(close-n)
    expected[release:] = .005*ramp(len(new)-release-1)[::-1]
    np.testing.assert_allclose(student.height_offset(v4), expected, atol=1e-14, rtol=0)
    p, R = student.forward(old[:, :7])
    q, S = student.forward(new[:, :7])
    np.testing.assert_allclose(q[:, 2]-p[:, 2], expected, atol=2e-6, rtol=0)
    np.testing.assert_allclose(q[:, :2], p[:, :2], atol=2e-6, rtol=0)
    np.testing.assert_allclose(S, R, atol=2e-6, rtol=0)


@pytest.mark.parametrize("bad", [np.array(.010), np.array([.005]), np.array(0), np.array(np.nan)])
def test_v4_only_accepts_the_declared_raise(dataset, bad):
    uv, a = dataset
    w = student.fit(uv, a, version=4)
    with pytest.raises(ValueError, match="grasp height"):
        student.model_version(dict(w, grasp_raise_m=bad))
    with pytest.raises(ValueError):
        student.model_version(dict(w, version=np.array(3)))


def test_v4_rejects_no_room_for_retreat(dataset):
    uv, a = dataset
    a[:, 72:-1, 7] = -1.
    with pytest.raises(ValueError, match="retreat"):
        student.fit(uv, a, version=4)
    prior = student.fit(uv, a, version=3)
    with pytest.raises(ValueError, match="schedule"):
        student.model_version(dict(prior, version=np.array(4), grasp_raise_m=np.array(.005)))


def test_v4_package_is_flat_and_still_requires_known_bytes(tmp_path):
    package = tmp_path/"portable.zip"
    data = {"model.npz": b"weights", "house_visual_il.py": b"raise AssertionError", "README.md": b"doc"}
    with ZipFile(package, "w") as z:
        for name, raw in data.items():
            z.writestr(name, raw)
        z.writestr("SHA256SUMS", "".join(f"{sha256(d).hexdigest()}  {k}\n" for k, d in data.items()))
    with pytest.raises(ValueError, match="Unknown frozen"):
        verifier.unpack_frozen(package, tmp_path, 4)
    assert not (tmp_path/"house_visual_il.py").exists()
    with pytest.raises(ValueError, match="Wrong ZIP"):
        verifier.unpack_frozen(package, tmp_path, 3)


def test_pre_v4_source_cannot_validate_v4():
    digest = verifier.FROZEN[3][0]
    record = dict(model_sha256=digest, model_files_sha256={"model.npz": digest},
                  policy_source_sha256={"house_visual_il.py": verifier.PRE_V4_COMMON})
    assert verifier.verify_reference(record, 3, digest) == "common_v1_v3"
    with pytest.raises(ValueError, match="Unknown evaluation source"):
        verifier.verify_reference(record, 4, digest)
