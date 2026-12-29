"""CPU-only unit tests. No simulator, models, or archived experiments."""
import numpy as np
import pytest

from scripts.diagnostics.house_righting.early_contacts import ORDER, audit


def sample(n=1178):
    row = dict(steps=n, executed_followup=n > 440)
    plan = np.ones((775 if n > 440 else 0, 8), np.float32)
    plan[215:640, 7] = -1
    t = dict(step=np.arange(n+1), step_dt_s=np.array(1/60), contact_order=np.array(ORDER),
             action=np.vstack((np.ones((440, 8), np.float32), plan[:n-440])),
             followup=plan, contacts=np.zeros((n+1, 7)), roof_bridge_norm_N=np.zeros(n+1))
    return row, t


def test_preclose_boundary_count_once_and_keep_peak_single_finger():
    row,t = sample()
    t["contacts"][[440, 441, 655, 656], 3:5] = [[12., 0.], [.2, .7], [.6, .5], [9., 9.]]
    r = audit(row, t)
    assert r["v4_sustained_close_first"] == 656
    for tag in ("v4_preclose_roof", "v4_before_sustained_roof"):
        assert r[tag+"_samples"] == 215
        assert r[tag+"_ticks"] == 2 and r[tag+"_first"] == 441
        assert r[tag+"_N"] == .7


def test_preconditioning_pulses_are_distinct_from_the_terminal_close():
    row,t = sample()
    # Two early pulses, then continuous closing from total step 654.
    t["followup"][[194, 198, 213, 214], 7] = -1
    t["followup"][640:646, 7] = -1
    t["action"][440:] = t["followup"][:738]
    t["contacts"][[635, 639, 654, 655], 4] = [.7, .5, 1.4, 1.]
    r = audit(row, t)
    assert r["v4_sustained_close_first"] == 654
    assert r["v4_before_sustained_roof_samples"] == 213
    assert r["v4_before_sustained_roof_ticks"] == 2 and r["v4_before_sustained_roof_N"] == .7
    assert r["v4_preclose_roof_ticks"] == 4 and r["v4_preclose_roof_N"] == 1.4


def test_lift_and_turn_do_not_count_pickup_or_normal_placement():
    row,t = sample(1200)
    t["roof_bridge_norm_N"][[662, 663, 755, 756, 936, 937, 1082]] = [9., 1.3, 1., .7, .8, 2., 6.]
    t["contacts"][[663, 1082], 0] = [-.9, 6.]
    r = audit(row, t)
    assert r["v4_lift_bridge_samples"] == 93 and r["v4_lift_bridge_first"] == 663
    assert r["v4_lift_bridge_ticks"] == 2 and r["v4_lift_bridge_N"] == 1.3
    assert r["v4_turn_bridge_samples"] == 181 and r["v4_turn_bridge_first"] == 756
    assert r["v4_turn_bridge_ticks"] == 2 and r["v4_turn_bridge_N"] == .8


def test_missing_v4_is_distinct_from_no_force_and_partial_execution():
    assert all(v is None for v in audit(*sample(440)).values())
    r = audit(*sample(441))
    assert r["v4_sustained_close_first"] is None
    assert r["v4_preclose_roof_samples"] == 1 and r["v4_preclose_roof_ticks"] == 0
    assert r["v4_preclose_roof_N"] == 0 and r["v4_preclose_roof_first"] is None
    r = audit(*sample(688))
    assert r["v4_lift_bridge_samples"] == 26 and r["v4_turn_bridge_ticks"] is None


@pytest.mark.parametrize("bad", ["order", "clock", "hz", "flag", "mismatch", "reopen",
                                 "nonbinary", "hold", "negative", "nan", "vertical", "shape"])
def test_malformed_inputs_rejected(bad):
    row,t = sample()
    if bad == "order":
        t["contact_order"] = t["contact_order"][::-1]
    elif bad == "clock":
        t["step"][662] -= 1
    elif bad == "hz":
        t["step_dt_s"] = 1/30
    elif bad == "flag":
        row["executed_followup"] = False
    elif bad == "mismatch":
        t["action"][650, 7] *= -1
    elif bad in ("reopen", "nonbinary", "hold"):
        k = dict(reopen=250, nonbinary=179, hold=646)[bad]
        t["followup"][k, 7] = dict(reopen=1, nonbinary=0, hold=-1)[bad]
        t["action"][440+k, 7] = t["followup"][k, 7]
    elif bad == "negative":
        t["contacts"][555, 4] = -.01
    elif bad == "nan":
        t["roof_bridge_norm_N"][700] = np.nan
    elif bad == "vertical":
        t["contacts"][700, 0] = -.5
    elif bad == "shape":
        t["contacts"] = t["contacts"][:-1]
    with pytest.raises(ValueError):
        audit(row, t)
