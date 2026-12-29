"""The deeper probe changes only the height of the first valid lowered grasp."""
import hashlib
import json

import numpy as np
import pytest

from scripts.diagnostics.house_righting import audit, grasp_dwell as gd, rollout


def harness(monkeypatch, *, reject_deeper=False):
    pose = dict(red=dict(xy_m=np.zeros(2), yaw_deg=0.),
                green=dict(xy_m=np.array([.04, .06]), yaw_deg=90.))
    prior = (pose, None, dict(ok=False, violations=['approach_bridge_gap'],
                             selected_yaw_deg=[0., 90.]), dict(narrow=False, open_gap_mm=-2.))
    grip = np.ones(775, np.float32)
    grip[215:640] = -1.
    calls = []

    def planner(model, q, red, green, gr, gg, *, ridge_drop_mm=0.):
        calls.append((red.copy(), green.copy(), ridge_drop_mm))
        cmd = np.ones((775, 8), np.float32)
        cmd[:, 0] = ridge_drop_mm
        cmd[:, 7] = grip
        return cmd, dict(ok=True, violations=[], selected_yaw_deg=[gr, gg])

    def sweep(q, cmd, p, gr):
        drop = float(cmd[0, 0])
        gap = 6. if drop in (1.5, 3.5, 5.5) else 4.
        if reject_deeper and drop == 3.5:
            gap = 5.499
        return gap, 8., 12.

    monkeypatch.setattr(gd, '_original', lambda *a: prior)
    monkeypatch.setattr(gd.base.planner, 'plan', planner)
    monkeypatch.setattr(gd, 'sweep', sweep)
    return prior, calls, lambda extra=0.: gd.plan({'grip': grip}, None, None, None, 0.,
                                               refine=True, extra_drop_mm=extra)


@pytest.mark.parametrize('extra', [2., 4.])
def test_deeper_probe_preserves_selected_shift_and_close_clock(monkeypatch, extra):
    _, calls, run = harness(monkeypatch)
    original = run()
    calls.clear()
    deeper = run(extra)
    assert original[3]['ridge_shift_mm'] == deeper[3]['ridge_shift_mm'] == -19.5
    assert original[3]['ridge_drop_mm'] == 1.5 and deeper[3]['ridge_drop_mm'] == 1.5+extra
    assert deeper[3]['extra_drop_mm'] == extra
    np.testing.assert_array_equal(original[1][:, 7], deeper[1][:, 7])
    np.testing.assert_array_equal(calls[-2][0], calls[-1][0])
    np.testing.assert_array_equal(calls[-2][1], calls[-1][1])


def test_new_height_must_pass_clearance_without_trying_a_new_lateral_point(monkeypatch):
    prior, calls, run = harness(monkeypatch, reject_deeper=True)
    assert run(2.) is prior
    assert [v[2] for v in calls if v[2]] == [.5, 1., 1.5, 3.5]


@pytest.mark.parametrize('bad', [-2., 1., 3., True, 2])
def test_unapproved_height_is_rejected_before_perception(monkeypatch, bad):
    monkeypatch.setattr(gd, '_original', lambda *a: pytest.fail('must reject before perception'))
    with pytest.raises(ValueError, match='extra ridge'):
        gd.plan(None, None, None, None, 0., refine=True, extra_drop_mm=bad)


def test_extra_height_requires_refined_handoff():
    with pytest.raises(ValueError, match='refine'):
        gd.plan(None, None, None, None, 0., extra_drop_mm=2.)


def test_both_parsers_default_to_original_height():
    for parser, request in ((rollout.build_parser(), ['--out-dir', 'new']),
                            (audit.build_parser(), ['run', '--out', 'new.csv'])):
        args = [*request, '--kind', 'vision', '--model-dir', 'v4']
        assert parser.parse_args(args).ridge_extra_drop_mm == 0.
        assert parser.parse_args([*args, '--ridge-extra-drop-mm', '2']).ridge_extra_drop_mm == 2.
        assert parser.parse_args([*args, '--ridge-extra-drop-mm', '4']).ridge_extra_drop_mm == 4.


@pytest.mark.parametrize('expected,declared', [(0., 2.), (2., 0.)])
def test_batch_cannot_silently_change_the_recorded_height(tmp_path, expected, declared):
    weight = tmp_path / 'model.npz'
    weight.write_bytes(b'weight')
    pin = hashlib.sha256(weight.read_bytes()).hexdigest()
    trial = dict(seed=9322, kind='vision', dt_s=1/60, camera_hz=30, prefix=440, cap=1200,
                 window=[411, 440], task=rollout.paired.TASK, warmup_steps=5,
                 raise_push=True, raise_mm=3, expected_model_sha256=pin,
                 ridge_extra_drop_mm=declared)
    (tmp_path / 'trial.json').write_text(json.dumps(trial))
    with pytest.raises(ValueError, match='trial ridge height'):
        audit.batch(tmp_path, 'vision', weight, raise_mm=3, pilot_seed=9322,
                    gate_trim=True, recovery=True, refined_handoff=True,
                    model_sha256=pin, ridge_extra_drop_mm=expected)
