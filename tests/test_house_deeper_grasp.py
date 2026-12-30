"""Keep the fixed-height probe separate from the opt-in bounded retry."""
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
    return prior, calls, lambda extra=0., **kw: gd.plan({'grip': grip}, None, None, None, 0.,
                                                       refine=True, extra_drop_mm=extra, **kw)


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


@pytest.mark.parametrize('failure', ['height_clearance', 'closing_clearance', 'height_ik', 'height_plan'])
def test_retry_only_examines_next_existing_point_after_a_real_refusal(monkeypatch, failure):
    prior, calls, run = harness(monkeypatch)
    planner = gd.base.planner.plan

    def patched(*args, **kwargs):
        cmd, meta = planner(*args, **kwargs)
        if cmd[0, 0] == 4.5:
            if failure == 'height_ik':
                raise np.linalg.LinAlgError('unreachable')
            if failure == 'height_plan':
                meta['selected_yaw_deg'] = [180., 90.]
        return cmd, meta

    def sweep(q, cmd, pose, heading):
        drop = cmd[0, 0]
        if drop == 4.5:
            if failure == 'height_clearance':
                return 5.499, 9., 9.
            if failure == 'closing_clearance' and cmd[211, 7] < 0:
                return 6., np.nan, 9.
        return (5.5 if drop else 4.), 9., 9.

    monkeypatch.setattr(gd.base.planner, 'plan', patched)
    monkeypatch.setattr(gd, 'sweep', sweep)
    assert run(4.) is prior
    calls.clear()
    _, cmd, meta, guard = run(4., retry_ridge=True)
    assert meta['ok'] and guard['ridge_shift_mm'] == -19.
    assert guard['rejected_before_retry'] == {'-18.5': failure}
    assert [c[2] for c in calls if c[2]] == [.5, 4.5, 1., 5.]
    assert (cmd[:, 0] == 5.).all() and np.flatnonzero(cmd[:, 7] < 0)[0] == 211
    assert guard['nominal_gap_mm'] == 5.5


def test_retry_exhaustion_keeps_original_failure_and_never_issues_a_command(monkeypatch):
    prior, calls, run = harness(monkeypatch)

    def sweep(q, cmd, pose, heading):
        drop = cmd[0, 0]
        return (6. if 0. < drop < 2. else 4.), 9., 9.

    monkeypatch.setattr(gd, 'sweep', sweep)
    pose, cmd, meta, guard = run(4., retry_ridge=True)
    assert cmd is None and meta is prior[2] and pose is prior[0]
    assert guard['rejected_before_retry'] == {v: 'height_clearance' for v in ('-18.5', '-19.0', '-19.5')}
    assert [c[2] for c in calls if c[2]] == [.5, 4.5, 1., 5., 1.5, 5.5]


def test_retry_without_height_retests_close_but_never_uses_a_lower_grasp(monkeypatch):
    prior, calls, run = harness(monkeypatch)

    def sweep(q, cmd, pose, heading):
        drop = cmd[0, 0]
        unsafe = not drop or (drop < 1.5 and cmd[211, 7] < 0)
        return (4. if unsafe else 6.), 9., 9.

    monkeypatch.setattr(gd, 'sweep', sweep)
    assert run() is prior
    calls.clear()
    _, cmd, _, guard = run(retry_ridge=True)
    assert [c[2] for c in calls if c[2]] == [.5, 1., 1.5]
    assert guard['ridge_drop_mm'] == 1.5 and 'extra_drop_mm' not in guard
    assert guard['rejected_before_retry'] == {'-18.5': 'closing_clearance', '-19.0': 'closing_clearance'}
    assert cmd[211, 7] < 0


@pytest.mark.parametrize('retry', [None, 0, 1, 'true'])
def test_retry_flag_is_strictly_boolean(monkeypatch, retry):
    _, _, run = harness(monkeypatch)
    with pytest.raises(ValueError, match='retry'):
        run(4., retry_ridge=retry)
    with pytest.raises(ValueError, match='ridge retry'):
        audit.check_ridge_height(dict(ridge_extra_drop_mm=4., retry_ridge=retry), 4., 'trial', retry_ridge=True)


@pytest.mark.parametrize('bad', [-2., 1., 3., True, 2])
def test_unapproved_height_is_rejected_before_perception(monkeypatch, bad):
    monkeypatch.setattr(gd, '_original', lambda *a: pytest.fail('must reject before perception'))
    with pytest.raises(ValueError, match='extra ridge'):
        gd.plan(None, None, None, None, 0., refine=True, extra_drop_mm=bad)


def test_extra_height_requires_refined_handoff():
    with pytest.raises(ValueError, match='refine'):
        gd.plan(None, None, None, None, 0., extra_drop_mm=2.)
    with pytest.raises(ValueError, match='refine'):
        gd.plan(None, None, None, None, 0., retry_ridge=True)


def test_both_parsers_default_to_original_height():
    for parser, request in ((rollout.build_parser(), ['--out-dir', 'new']),
                            (audit.build_parser(), ['run', '--out', 'new.csv'])):
        args = [*request, '--kind', 'vision', '--model-dir', 'v4']
        assert parser.parse_args(args).ridge_extra_drop_mm == 0.
        assert not parser.parse_args(args).retry_ridge
        assert parser.parse_args([*args, '--retry-ridge']).retry_ridge
        assert parser.parse_args([*args, '--ridge-extra-drop-mm', '2']).ridge_extra_drop_mm == 2.
        assert parser.parse_args([*args, '--ridge-extra-drop-mm', '4']).ridge_extra_drop_mm == 4.


@pytest.mark.parametrize('expected,declared', [
    (0., 2.), (2., 0.), (0., False), (0., 0), (4., 4), (0., None), (0., np.nan),
])
def test_batch_cannot_silently_change_the_recorded_height(tmp_path, expected, declared):
    weight = tmp_path / 'model.npz'
    weight.write_bytes(b'weight')
    pin = hashlib.sha256(weight.read_bytes()).hexdigest()
    trial = dict(seed=9322, kind='vision', dt_s=1/60, camera_hz=30, prefix=440, cap=1200,
                 window=[411, 440], task=rollout.paired.TASK, warmup_steps=5,
                 raise_push=True, raise_mm=3, expected_model_sha256=pin,
                 ridge_extra_drop_mm=declared)
    if declared is None:
        del trial['ridge_extra_drop_mm']
    (tmp_path / 'trial.json').write_text(json.dumps(trial))
    with pytest.raises(ValueError, match='trial ridge height'):
        audit.batch(tmp_path, 'vision', weight, raise_mm=3, pilot_seed=9322,
                    gate_trim=True, recovery=True, refined_handoff=True,
                    model_sha256=pin, ridge_extra_drop_mm=expected)


@pytest.mark.parametrize('scope', ['summary', 'batch episode', 'episode', 'partial episode'])
def test_zero_height_cannot_be_omitted_or_replaced_with_false(tmp_path, monkeypatch, scope):
    # JSON false equals 0.0 in a dict comparison. Check both copies independently.
    weight = tmp_path / 'model.npz'
    weight.write_bytes(b'weight')
    pin = rollout.digest(weight)
    monkeypatch.setattr(rollout, 'source_files', lambda *a, **k: (weight,))
    monkeypatch.setattr(audit, 'load_side_model', lambda _: None)
    flags = dict(seed=9322, kind='vision', indices=[56], raise_push=True, raise_mm=3,
                 gate_trim=True, recovery=True, refined_handoff=True, ridge_extra_drop_mm=0., retry_ridge=False,
                 pixel_margin=False)
    rollout.save(tmp_path/'trial.json', dict(
        **flags, dt_s=1/60, camera_hz=30, prefix=440, cap=1200, window=[411, 440],
        task=rollout.paired.TASK, warmup_steps=5, expected_model_sha256=pin,
        source_sha256={'model.npz': pin}))
    rollout.save(tmp_path/'probe.json', dict(
        sensor_names=audit.LINKS, target_names=audit.TARGETS,
        pair_column_mapping=[[j for j in range(len(audit.TARGETS)) if j != 6+i]
                             for i in range(len(audit.LINKS))]))
    episode = dict(index=56, recovery=True, refined_handoff=True, ridge_extra_drop_mm=0., retry_ridge=False,
                   pixel_margin=False)
    folder = tmp_path/'ep056'
    folder.mkdir()
    rollout.save(folder/'reset.json', {})
    if scope == 'partial episode':
        del episode['ridge_extra_drop_mm']
    else:
        summary = dict(**flags, aa=2, physics_dt_s=1/60, episodes=[episode.copy()],
                       protocol_sha256=rollout.digest(tmp_path/'trial.json'),
                       success_source_sha256=rollout.digest(audit.shared.SIM/'success.py'),
                       startup_source_sha256=rollout.digest(audit.shared.SIM/'startup.py'))
        if scope == 'summary':
            del summary['ridge_extra_drop_mm']
        elif scope == 'batch episode':
            summary['episodes'][0]['ridge_extra_drop_mm'] = False
        else:
            episode['ridge_extra_drop_mm'] = False
        rollout.save(tmp_path/'summary.json', summary)
    rollout.save(folder/'summary.json', episode)
    with pytest.raises(ValueError, match=scope.removeprefix('partial ')+' ridge height'):
        audit.batch(tmp_path, 'vision', weight, raise_mm=3, pilot_seed=9322,
                    gate_trim=True, recovery=True, refined_handoff=True,
                    model_sha256=pin, indices=[56])


def test_older_runner_cannot_claim_new_checkpoint_or_height(tmp_path, monkeypatch):
    weight = tmp_path/'model.npz'
    weight.write_bytes(b'rebuilt')
    pin = rollout.digest(weight)
    manifest = {'rollout.py': next(iter(audit.PRE_RECOVERY)), 'model.npz': pin}
    monkeypatch.setattr(rollout, 'source_files', lambda *a, **k: (tmp_path/'rollout.py', weight))
    with pytest.raises(ValueError, match='historical checkpoint'):
        audit.sources(manifest, weight, pilot_seed=9323, model_sha256=pin)
    audit.check_ridge_height({}, 0., 'trial', pre_ridge=True)
    with pytest.raises(ValueError, match='ridge height'):
        audit.check_ridge_height({'ridge_extra_drop_mm': 0.}, 0., 'trial', pre_ridge=True)
