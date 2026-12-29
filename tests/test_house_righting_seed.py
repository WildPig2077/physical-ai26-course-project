"""CPU-only checks for selecting a second fallen-roof family set."""
import hashlib

import pytest

from scripts.diagnostics.house_righting import audit, rollout


def test_parsers_default_to_original_seed_and_accept_only_second_seed():
    shared = ["--kind", "vision", "--model-dir", "v4", "--raise-mm", "3"]
    for parser, args in ((rollout.build_parser(), ["--out-dir", "new"]),
                         (audit.build_parser(), ["run", "--out", "new.csv"])):
        assert parser.parse_args(shared+args).pilot_seed==9317
        assert parser.parse_args(shared+args+["--pilot-seed", "9318"]).pilot_seed==9318
        with pytest.raises(SystemExit):
            parser.parse_args(shared+args+["--pilot-seed", "9319"])


def test_pilot_changes_the_family_not_the_shared_seed_or_roll_pairing():
    ids = list(range(56,80))
    original = rollout.case_specs(ids)
    new = rollout.case_specs(ids,pilot_seed=9318)
    assert original[56][0]["family_seed"]==1163591982
    assert new[56][0]["family_seed"]==734701360
    assert not {s[0]["family_seed"] for s in original.values()} & {s[0]["family_seed"] for s in new.values()}
    assert len({s[0]["family_seed"] for s in new.values()})==12
    for i in ids[::2]:
        assert new[i][:-1]==new[i+1][:-1]
        assert new[i][1]=="E" and (new[i][-1],new[i+1][-1])==(-90,90)
        assert new[i][0]["red_center_xy_m"]!=original[i][0]["red_center_xy_m"]
    assert rollout.yaw.SEED==9317 and rollout.case_specs(ids)==original
    assert set(rollout.case_specs([54,55]))=={54,55}


@pytest.mark.parametrize("seed,index", [(9318,54),(9318,55),(9318,80),(9318,56.0),(9319,56),(9318.,56)])
def test_wrong_seed_or_calibration_rejected_in_full_manifest_and_subset(seed,index):
    with pytest.raises(ValueError):
        rollout.case_specs([index],pilot_seed=seed)
    with pytest.raises(ValueError):
        audit.select([index,57],[57],pilot_seed=seed)


def test_seed_and_legacy_hash_cannot_be_swapped(tmp_path,monkeypatch):
    weight = tmp_path/"model.npz"
    weight.write_bytes(b"dummy")
    sha = hashlib.sha256(b"dummy").hexdigest()
    monkeypatch.setattr(audit.yaw,"FROZEN",{4:(sha,)})
    monkeypatch.setitem(audit.LEGACY,"model.npz",sha)
    original = audit.LEGACY.copy()
    original.pop("run_e.py")
    original.update(audit.LEGACY_HEIGHTS[3])
    new = {**original, "run_yaw.py": "b13fa5a936517fc50a8675015e1f844a02f86f41b024a8d516e5128da9de62a1"}
    for seed,record,wrong in ((9317,original,new),(9318,new,original)):
        audit.sources(record,weight,legacy=True,raise_mm=3,pilot_seed=seed)
        with pytest.raises(ValueError,match="manifest"):
            audit.sources(wrong,weight,legacy=True,raise_mm=3,pilot_seed=seed)
    with pytest.raises(ValueError,match="only the 3 mm"):
        audit.sources(new,weight,legacy=True,raise_mm=4,pilot_seed=9318)
    with pytest.raises(ValueError,match="manifest"):
        audit.sources({**new,"raise_push3.py":"bad"},weight,legacy=True,raise_mm=3,pilot_seed=9318)
    assert audit.LEGACY["run_yaw.py"]==original["run_yaw.py"]
