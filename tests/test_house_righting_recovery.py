"""Keep the side-recovery program separate from the scoring and v4 assets."""
import hashlib

import numpy as np
import pytest

from scripts.diagnostics.house_righting import audit, rollout, side_plan


def test_never_repeat_the_lift_when_only_raised_path_fails(monkeypatch):
    q = np.r_[0., np.deg2rad(-34), 0., -3*np.pi/4, 0., np.pi/2, np.pi/4, .04, .04].astype("f4")
    case = dict(red_xy=[3.3463975015353973, .8278163653807723], red_yaw_deg=50.9375,
                roll_deg=90, green_xy=[3.210472570102288, .8924496415382033],
                green_yaw_deg=14.6875)
    # Synthetic 5 mm clearance boundary. Numerical variation may move the
    # unraised solution to either side. In no case can two lifts be added.
    paths, plan = side_plan.path(q, **case)
    tip = side_plan.geometry(np.r_[paths["push"][-1], .04, .04], plan)[0,0]
    assert tip <= 32.01
    rejected = dict(ok=False, violations=["tool_bridge"], roof_bridge_mm=9., ik_error_um=.02)
    monkeypatch.setattr(side_plan.raised_push, "path", lambda *a, **kw: (paths, rejected))
    monkeypatch.setattr(side_plan, "_candidate", lambda *a: pytest.fail("second lift"))
    assert side_plan.path(q, **case)[1] is rejected


def test_extra_development_families_are_disjoint_and_paired():
    seen = set()
    ids = list(range(56, 80))
    for seed in (9317, 9318, 9321, 9322, 9323):
        cases = rollout.case_specs(ids, pilot_seed=seed)
        families = {record[0]["family_seed"] for record in cases.values()}
        assert len(families) == 12 and seen.isdisjoint(families)
        seen.update(families)
        for i in ids[::2]:
            assert cases[i][:-1] == cases[i+1][:-1]
            assert (cases[i][-1], cases[i+1][-1]) == (-90, 90)
    with pytest.raises(ValueError):
        rollout.case_specs([54], pilot_seed=9322)


@pytest.mark.parametrize("n,flag,hits", [
    (440, True, [440]), (440, False, [440]), (441, True, [440]),
    (439, False, []), (1199, False, []), (1201, True, [1201]),
    (1178, True, [1177, 1178]), (1200, False, [1200]),
])
def test_no_credit_for_prefix_only_or_late_stop(n, flag, hits):
    with pytest.raises(ValueError, match="sustained"):
        audit.check_stop(n, flag, hits)


def test_full_window_can_end_at_cap_and_rejected_push_is_a_failure():
    assert audit.K == 440
    for end, ok, hits in [(440, False, []), (1178, True, [1178]),
                          (1200, True, [1200]), (1200, False, [])]:
        audit.check_stop(end, ok, hits)


@pytest.fixture
def inventory(tmp_path, monkeypatch):
    # No need to install the simulation assets for this inventory check.
    weight = tmp_path/"model.npz"
    weight.write_bytes(b"synthetic model for the audit")
    digest = hashlib.sha256(weight.read_bytes()).hexdigest()
    monkeypatch.setattr(audit.yaw, "FROZEN", {4: (digest,)})
    files = rollout.source_files(weight, raise_mm=3, gate_trim=True, recovery=True)
    standins = {}
    for path in files:
        copy = tmp_path/path.name
        if copy != weight:
            copy.write_bytes(path.name.encode("ascii"))
        standins[path.name] = copy
    public = rollout.source_files

    def local_sources(*args, **kwargs):
        return tuple(standins[p.name] for p in public(*args, **kwargs))

    monkeypatch.setattr(rollout, "source_files", local_sources)
    return weight, {k: hashlib.sha256(p.read_bytes()).hexdigest() for k, p in standins.items()}


def test_recovery_requires_the_full_controller_and_the_original_success_source(inventory):
    weight, manifest = inventory
    kw = dict(raise_mm=3, gate_trim=True, recovery=True, pilot_seed=9321)
    assert not audit.sources(manifest, weight, **kw)
    for name in ("side_plan.py", "grasp_guard.py", "grasp_dwell.py", "side_reposition.py",
                 "gate_lead.py", "place_trim.py", "release_guard.py", "success.py"):
        with pytest.raises(ValueError, match="inventory"):
            audit.sources({k:v for k,v in manifest.items() if k != name}, weight, **kw)
        with pytest.raises(ValueError, match="source mismatch"):
            audit.sources({**manifest, name:"0"*64}, weight, **kw)
    for wrong in ({"gate_trim":False}, {"recovery":False}, {"raise_mm":2}):
        with pytest.raises(ValueError):
            audit.sources(manifest, weight, **{**kw, **wrong})


def test_pinned_base_launchers_cannot_be_swapped_between_seeds_or_claim_recovery(inventory):
    weight, manifest = inventory
    options = dict(raise_mm=3, gate_trim=True)
    base = {p.name: manifest[p.name] for p in rollout.source_files(weight, **options)}
    for sha, seeds in audit.PRE_RECOVERY.items():
        original = {**base, "rollout.py":sha}
        seed = seeds[-1]
        assert not audit.sources(original, weight, pilot_seed=seed, **options)
        for wrong in set((9318, 9321, 9322, 9323))-set(seeds):
            with pytest.raises(ValueError, match="wrong pre-recovery"):
                audit.sources(original, weight, pilot_seed=wrong, **options)
        with pytest.raises(ValueError, match="wrong pre-recovery"):
            audit.sources({**manifest, "rollout.py":sha}, weight, pilot_seed=seed,
                          recovery=True, **options)


def test_new_handoff_cannot_be_claimed_by_the_original_recordings(inventory):
    weight, manifest = inventory
    original = {**manifest, "rollout.py": audit.FIRST_RECOVERY_RUNNER,
                "grasp_dwell.py": audit.FIRST_DWELL, "side_plan.py": audit.FIRST_SIDE_PLAN,
                "release_guard.py": audit.FIRST_RELEASE}
    options = dict(raise_mm=3, gate_trim=True, recovery=True, pilot_seed=9321)
    for key in ("grasp_dwell.py", "release_guard.py", "side_plan.py"):
        with pytest.raises(ValueError, match="wrong first recovery"):
            audit.sources({**original, key:manifest[key]}, weight, **options)
    for wrong in (dict(pilot_seed=9323), dict(refined_handoff=True)):
        with pytest.raises(ValueError, match="wrong first recovery"):
            audit.sources(original, weight, **{**options, **wrong})
    assert not audit.sources(manifest, weight, **options, refined_handoff=True)
    with pytest.raises(ValueError, match="invalid release"):
        audit.sources(manifest, weight, gate_trim=True, raise_mm=3, refined_handoff=True)


@pytest.mark.parametrize("mode", ["known", "hold", "vision"])
def test_refined_handoff_is_optional_and_cannot_run_without_recovery(mode):
    inputs = ["--kind", mode, "--model-dir", "model"]
    for parser, args in ((rollout.build_parser(), ["--out-dir","run"]),
                         (audit.build_parser(), ["run","--out","report.csv"])):
        assert not parser.parse_args(inputs+args).refined_handoff
        assert parser.parse_args(inputs+args+["--refined-handoff"]).refined_handoff
    pytest.importorskip("torch")
    with pytest.raises(ValueError, match="requires --recovery"):
        rollout.trial(None, None, mode, None, None, None, None, None, 56, refined_handoff=True)
