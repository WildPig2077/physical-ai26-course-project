"""Release diagnostics use physical step numbers, not zero-based action indices."""
import numpy as np
import pytest

from pathlib import Path

from scripts.advanced import verify_house_visual_il as verify
from scripts.diagnostics.house_release_check import CONTACTS, reference_model, release_metrics


def sample():
    action = np.ones((650, 8))
    action[215:640, 7] = -1
    loads = np.zeros((651, 7))
    loads[:218, 2] = 1.  # roof on table
    loads[218:642, 3:5] = 2.  # each finger on roof
    loads[643:, 0] = 1.  # roof on bridge
    return dict(action=action, step=np.arange(651), step_dt_s=1/60, contacts=loads,
                contact_order=np.array(CONTACTS), lowest_gap_m=np.zeros(651))


def test_table_recontact_requires_initial_unloading_and_checks_preceding_step():
    d = sample()
    d["contacts"][:225, 2] = 1.
    assert release_metrics(d)["table_recontact_steps_220_265"] == 0
    d["contacts"][219, 2] = 0.
    d["contacts"][265:267, 2] = 1.
    r = release_metrics(d)
    assert (r["table_recontact_onsets_220_265"], r["table_recontact_steps_220_265"]) == (2, 6)
    d["contacts"][218, 2], d["contacts"][219, 2] = 0., 1.
    r = release_metrics(d)
    assert (r["table_recontact_onsets_220_265"], r["table_recontact_steps_220_265"]) == (1, 6)


def test_detach_includes_same_step_support_and_last_recorded_force():
    d = sample()
    d["lowest_gap_m"][642] = -.00025
    d["contacts"][641:643, 0] = [9., 3.]
    r = release_metrics(d)
    assert r["detached_step"] == 642 and r["lowest_gap_at_detach_mm"] == -.25
    assert r["no_finger_no_support_steps_640_646"] == 0
    assert r["peak_roof_on_bridge_z_from_detach_N"] == 3.
    d["contacts"][-1, 0] = 4.
    assert release_metrics(d)["peak_roof_on_bridge_z_from_detach_N"] == 4.


def test_one_finger_or_table_load_prevents_unsupported_classification():
    d = sample()
    d["contacts"][642:648, 0] = 0.
    d["contacts"][642, 4] = 1.
    d["contacts"][643, 2] = 1.
    r = release_metrics(d)
    assert r["detached_step"] == 643
    assert r["no_finger_no_support_steps_640_646"] == 3  # 644, 645, 646 only
    d["contacts"][640:, 3:5] = 0.
    r = release_metrics(d)
    assert r["no_finger_no_support_steps_640_646"] == 6
    assert r["detached_step"] is r["lowest_gap_at_detach_mm"] is r["peak_roof_on_bridge_z_from_detach_N"] is None


def test_rejects_shifted_steps_wrong_command_and_nonfinite_gap():
    for key, index, value in (("step", 219, 218), ("action", (640, 7), -1), ("lowest_gap_m", 642, np.nan)):
        d = sample()
        d[key][index] = value
        with pytest.raises(ValueError):
            release_metrics(d)


@pytest.mark.parametrize("version", [3, 4])
def test_release_audit_binds_checkpoint_and_source(version):
    digest, source = verify.FROZEN[version]
    d = dict(model_sha256=digest, model_files_sha256={"model.npz": digest},
             policy_source_sha256={"house_visual_il.py": source})
    assert reference_model(d) == f"v{version}"
    d["policy_source_sha256"]["house_visual_il.py"] = verify.student._digest(Path(verify.student.__file__))
    assert reference_model(d) == f"v{version}"
    for bad in (dict(d, policy_source_sha256={"house_visual_il.py": "unknown"}),
                dict(d, model_sha256="unknown"), dict(d, model_files_sha256={"model.npz": "unknown"})):
        with pytest.raises(ValueError):
            reference_model(bad)
