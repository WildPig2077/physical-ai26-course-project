"""CPU checks for the synthetic S0 data contract. No simulator or model weights."""

import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from scripts.diagnostics import toy_blocks_act_smoke as smoke


def test_synthetic_contract_and_lag():
    assert smoke.LENGTH >= smoke.CHUNK == 100
    assert smoke.EPISODES >= 2
    frames = smoke.synthetic_episode(0)
    first, second, third = next(frames), next(frames), next(frames)
    assert set(first) == {
        "observation.state",
        "observation.images.wrist",
        "observation.images.front",
        "action",
        "task",
    }
    assert first["task"] and first["action"].shape == (8,)
    np.testing.assert_allclose(first[smoke.STATE], [*smoke.HOME, 0.04, 0.04])
    for key in (smoke.FRONT, smoke.WRIST):
        assert first[key].shape == (480, 640, 3) and first[key].dtype == np.uint8
        assert not np.array_equal(first[key], second[key])
    assert not np.array_equal(first[smoke.FRONT], first[smoke.WRIST])
    assert not np.array_equal(second[smoke.STATE][:7], second["action"][:7])
    np.testing.assert_allclose(third[smoke.STATE][:7], 0.75 * smoke.HOME + 0.25 * second["action"][:7], atol=3e-7)


def test_targets_are_absolute_and_gripper_is_binary():
    actions = np.stack([frame["action"] for frame in smoke.synthetic_episode(1)])
    assert actions.shape == (smoke.LENGTH, 8) and actions.dtype == np.float32
    assert np.max(np.abs(actions[:, :7] - smoke.HOME)) < 0.016
    assert set(actions[:, 7]) == {-1, 1}


def test_student_inputs_exclude_metadata_and_targets_at_inference():
    batch = next(smoke.synthetic_episode(0))
    batch.update(action_is_pad=False, object_pose=None, teacher_velocity=None, future_rgb=None)
    expected = {smoke.WRIST, smoke.FRONT, smoke.STATE}
    assert set(smoke.student_inputs(batch)) == expected
    assert set(smoke.student_inputs(batch, training=True)) == expected | {"action", "action_is_pad"}
    del batch[smoke.WRIST]
    with pytest.raises(KeyError):
        smoke.student_inputs(batch)


@pytest.mark.parametrize("name", ["..", "../real", "dataset/run", ""])
def test_run_cannot_redirect_output(monkeypatch, tmp_path, name):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["smoke", "--run", name])
    with pytest.raises(SystemExit) as caught:
        smoke.main()
    assert caught.value.code == 2
    assert not list(tmp_path.iterdir())


def test_real_lerobot_reader_and_episode_boundaries(monkeypatch, tmp_path):
    monkeypatch.setenv("HF_HOME", str(tmp_path / "cache"))
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    monkeypatch.setenv("HF_DATASETS_OFFLINE", "1")
    # Small fixture, same encoder, decoder and ACT delta timestamps as the training run.
    monkeypatch.setattr(smoke, "LENGTH", 8)
    monkeypatch.setattr(smoke, "CHUNK", 4)
    root = tmp_path / "synthetic"
    pytest.importorskip("lerobot")
    if sys.platform == "win32":
        # PyAV can have been imported during pytest collection. SVT-AV1 then writes to
        # a closed capture handle from its encoder threads. Give them a stable stderr.
        subprocess.run(
            [
                sys.executable,
                "-B",
                "-c",
                "import sys; from pathlib import Path; "
                "from scripts.diagnostics import toy_blocks_act_smoke as smoke; "
                "smoke.LENGTH = int(sys.argv[1]); smoke.create_dataset(Path(sys.argv[2]))",
                str(smoke.LENGTH),
                str(root),
            ],
            cwd=Path(smoke.__file__).resolve().parents[2],
            capture_output=True,
            check=True,
        )
    else:
        smoke.create_dataset(root)
    from lerobot.configs.default import DatasetConfig
    from lerobot.configs.train import TrainPipelineConfig
    from lerobot.datasets.factory import make_dataset
    from lerobot.policies.act.configuration_act import ACTConfig

    cfg = TrainPipelineConfig(
        dataset=DatasetConfig(repo_id=smoke.REPO_ID, root=str(root), video_backend="pyav"),
        policy=ACTConfig(device="cpu", chunk_size=4, n_action_steps=4, pretrained_backbone_weights=None),
    )
    dataset = make_dataset(cfg)
    loader = smoke.training_loader(dataset, cfg)
    assert sorted(loader.sampler) == [0, 1, 2, 3, 4, 8, 9, 10, 11, 12]
    assert dataset.features[smoke.STATE]["names"] == smoke.JOINTS
    assert dataset[4]["action_is_pad"].tolist() == [False] * 4
    assert dataset[5]["action_is_pad"].tolist() == [False, False, False, True]
    assert dataset[8]["task"] == smoke.TASK
    assert dataset[8][smoke.FRONT].shape == dataset[8][smoke.WRIST].shape == (3, 480, 640)
