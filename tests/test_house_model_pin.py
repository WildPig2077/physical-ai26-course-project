"""A rebuilt checkpoint must be pinned explicitly in execution and audit."""
import hashlib
import json

import numpy as np
import pytest

from scripts.diagnostics.house_righting import audit, rollout


@pytest.fixture
def checkpoint(tmp_path, monkeypatch):
    path = tmp_path / "model.npz"
    path.write_bytes(b"rebuilt-checkpoint")
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    historical = hashlib.sha256(b"historical-checkpoint").hexdigest()
    monkeypatch.setitem(rollout.yaw.FROZEN, 4, (historical, "test"))
    return path, actual, historical


def test_rebuilt_checkpoint_requires_the_callers_explicit_pin(checkpoint):
    path, actual, historical = checkpoint
    with pytest.raises(ValueError, match="checkpoint"):
        rollout.check_checkpoint(path)
    assert rollout.check_checkpoint(path, actual) == actual
    with pytest.raises(ValueError, match="checkpoint"):
        rollout.check_checkpoint(path, historical)


def test_historical_default_and_legacy_archive_keep_the_original_pin(checkpoint):
    path, actual, historical = checkpoint
    with pytest.raises(ValueError, match="legacy"):
        rollout.check_checkpoint(path, actual, legacy=True)
    path.write_bytes(b"historical-checkpoint")
    assert rollout.check_checkpoint(path) == historical
    assert rollout.check_checkpoint(path, historical, legacy=True) == historical


@pytest.mark.parametrize("value", ["", "a" * 63, "a" * 65, "A" * 64, "g" * 64, " " + "a" * 64])
def test_malformed_pin_is_rejected_before_running(value):
    for parser, request in ((rollout.build_parser(), ["--out-dir", "new"]),
                            (audit.build_parser(), ["run", "--out", "new.csv"])):
        with pytest.raises(SystemExit):
            parser.parse_args([*request, "--kind", "vision", "--model-dir", "v4",
                               "--model-sha256", value])


def test_both_cli_parsers_require_an_explicit_opt_in(checkpoint):
    _, actual, _ = checkpoint
    for parser, request in ((rollout.build_parser(), ["--out-dir", "new"]),
                            (audit.build_parser(), ["run", "--out", "new.csv"])):
        args = [*request, "--kind", "vision", "--model-dir", "v4"]
        assert parser.parse_args(args).model_sha256 is None
        assert parser.parse_args([*args, "--model-sha256", actual]).model_sha256 == actual


def test_new_pin_does_not_bypass_source_inventory_checks(checkpoint, monkeypatch):
    path, actual, historical = checkpoint
    monkeypatch.setattr(rollout, "source_files", lambda *a, **k: (path,))
    manifest = {"model.npz": actual}
    assert audit.sources(manifest, path, model_sha256=actual) is False
    with pytest.raises(ValueError, match="checkpoint"):
        audit.sources(manifest, path)
    with pytest.raises(ValueError, match="source mismatch"):
        audit.sources({"model.npz": historical}, path, model_sha256=actual)


@pytest.mark.parametrize("declared", [None, "0" * 64])
def test_batch_rejects_missing_or_changed_run_pin(checkpoint, declared):
    path, actual, _ = checkpoint
    trial = dict(seed=9322, kind="vision", dt_s=1/60, camera_hz=30,
                 prefix=440, cap=1200, window=[411, 440], task=rollout.paired.TASK,
                 warmup_steps=5, raise_push=True, raise_mm=3)
    if declared is not None:
        trial["expected_model_sha256"] = declared
    (path.parent / "trial.json").write_text(json.dumps(trial))
    with pytest.raises(ValueError, match="trial checkpoint pin"):
        audit.batch(path.parent, "vision", path, raise_mm=3, pilot_seed=9322,
                    model_sha256=actual)


@pytest.mark.parametrize("count,close,release", [(775, 215, 640), (774, 215, 640),
                                               (776, 215, 640), (775, 214, 640), (775, 215, 639)])
def test_rebuilt_v4_must_match_the_side_controllers_fixed_clock(tmp_path, count, close, release):
    grip = np.ones(count)
    grip[close:release] = -1.
    model = dict(version=np.array(4), sigma=np.array(4), startup_end=np.array(close//2),
                 grasp_raise_m=np.array(.005), beta=np.zeros((2, 5)), xy0=np.zeros((2, 2)),
                 mean_p=np.zeros((count, 3)), mean_R=np.tile(np.eye(3), (count, 1, 1)),
                 gains=np.zeros((count, 2)), reference=np.zeros((count, 7)),
                 grip=grip, events=np.array([close, release]))
    weight = tmp_path / 'model.npz'
    np.savez(weight, **model)
    # These are all valid v4 archives; only one fits this controller's clock.
    assert rollout.yaw.student.VisualIL(weight, expected_version=4).version == 4
    if (count, close, release) == (775, 215, 640):
        assert rollout.load_side_model(weight)['grip'].shape == (775,)
    else:
        with pytest.raises(ValueError, match='775 rows'):
            rollout.load_side_model(weight)
