"""Local S0 wiring check on synthetic data only. Never use these weights on hardware.

From the project root, with LeRobot 0.4.4 and CUDA:
    python -B scripts/diagnostics/toy_blocks_act_smoke.py --run s0-next
Use a new run name for each invocation. No recorded dataset is accepted.
"""

import argparse
import json
import os
import sys
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

import numpy as np

OUTPUT = Path("outputs/entry-level/us3/t027")
REPO_ID = "local/toy-blocks-synthetic"
FPS, EPISODES, LENGTH, CHUNK = 60, 2, 160, 100
STATE = "observation.state"
WRIST, FRONT = "observation.images.wrist", "observation.images.front"
OBSERVATIONS = (WRIST, FRONT, STATE)
JOINTS = [f"panda_joint{i}.pos" for i in range(1, 8)] + ["panda_finger_joint1.pos", "panda_finger_joint2.pos"]
# Reset angles (rad) and task text from toy_blocks_collection_env_cfg.py.
HOME = np.array([0, -1, 0, -3, 0, 2, 1], dtype=np.float32) * (np.pi / 4)
TASK = "pick up the bridge, the cylinder and the triangle and place them into the storage box."


def synthetic_episode(episode):
    """Emulate lagged position readings before each command, without running physics."""
    state = np.array([*HOME, 0.04, 0.04], dtype=np.float32)
    for t in range(LENGTH):
        phase = 2 * np.pi * t / LENGTH
        target = HOME + (-1) ** episode * 0.015 * np.sin(phase * np.arange(1, 8))
        grip = -1 if 65 <= t < 95 else 1
        action = np.array([*target, grip], dtype=np.float32)

        # Distinct moving patterns allow front/wrist swaps to be detected after decoding.
        front = np.full((480, 640, 3), (45, 76 + 35 * episode, 135), dtype=np.uint8)
        wrist = np.full_like(front, (142, 70 + 35 * episode, 45))
        x, y = 70 + 3 * t, 40 + 2 * t
        front[170:260, x : x + 90] = (45, 200, 85)
        wrist[y : y + 90, 240:330] = (60, 125, 240)
        yield {STATE: state.copy(), "action": action, WRIST: wrist, FRONT: front, "task": TASK}

        state[:7] += 0.25 * (target - state[:7])
        state[7:] = np.clip(state[7:] + grip * 0.002, 0.0, 0.04)


def create_dataset(root):
    from lerobot.datasets.lerobot_dataset import LeRobotDataset

    features = {
        "action": {"dtype": "float32", "shape": (8,), "names": [f"dim_{i}" for i in range(8)]},
        STATE: {"dtype": "float32", "shape": (9,), "names": JOINTS},
    }
    for camera in (WRIST, FRONT):
        features[camera] = {"dtype": "video", "shape": (480, 640, 3), "names": ["height", "width", "channels"]}
    dataset = LeRobotDataset.create(
        REPO_ID,
        root=root,
        fps=FPS,
        robot_type="franka_panda",
        features=features,
        video_backend="pyav",
        streaming_encoding=True,
        vcodec="libsvtav1",
        encoder_threads=4,
    )
    for episode in range(EPISODES):
        for frame in synthetic_episode(episode):
            dataset.add_frame(frame)
        dataset.save_episode(parallel_encoding=False)
    dataset.finalize()


def training_loader(dataset, cfg):
    import torch
    from lerobot.datasets.sampler import EpisodeAwareSampler

    episodes = dataset.meta.episodes
    if (dataset.num_episodes, dataset.num_frames) != (EPISODES, EPISODES * LENGTH):
        raise ValueError("Unexpected dataset length")
    for end in episodes["dataset_to_index"]:
        tail = dataset[end - 1]
        if tail["action_is_pad"].tolist() != [False] + [True] * (CHUNK - 1):
            raise ValueError("Terminal padding mask crosses episode boundary")
        torch.testing.assert_close(tail["action"], tail["action"][0].expand_as(tail["action"]))

    # Keep all 100 labels in the same episode, including its last complete window.
    sampler = EpisodeAwareSampler(
        episodes["dataset_from_index"],
        episodes["dataset_to_index"],
        drop_n_last_frames=CHUNK - 1,
        shuffle=True,
    )
    return torch.utils.data.DataLoader(dataset, sampler=sampler, batch_size=cfg.batch_size, num_workers=0)


def student_inputs(batch, *, training=False):
    """Select current observations, with target and padding only for supervised updates."""
    keys = OBSERVATIONS + (("action", "action_is_pad") if training else ())
    return {key: batch[key] for key in keys}


def train(run):
    import torch
    from accelerate import Accelerator
    from lerobot.configs.default import DatasetConfig, WandBConfig
    from lerobot.configs.train import TrainPipelineConfig
    from lerobot.datasets.factory import make_dataset
    from lerobot.optim.factory import make_optimizer_and_scheduler
    from lerobot.policies.act.configuration_act import ACTConfig
    from lerobot.policies.factory import get_policy_class, make_policy, make_pre_post_processors
    from lerobot.scripts.lerobot_train import update_policy
    from lerobot.utils.logging_utils import AverageMeter, MetricsTracker
    from lerobot.utils.random_utils import set_seed
    from lerobot.utils.train_utils import get_step_checkpoint_dir, save_checkpoint

    accelerator = Accelerator(mixed_precision="no")
    if accelerator.device.type != "cuda" or accelerator.num_processes != 1:
        raise RuntimeError("Use one local CUDA process")
    cfg = TrainPipelineConfig(
        dataset=DatasetConfig(repo_id=REPO_ID, root=str(run / "dataset"), video_backend="pyav"),
        policy=ACTConfig(
            device="cuda", chunk_size=CHUNK, n_action_steps=CHUNK, pretrained_backbone_weights=None, push_to_hub=False
        ),
        output_dir=run / "train",
        seed=42,
        steps=8,
        batch_size=2,
        num_workers=0,
        log_freq=1,
        save_freq=8,
        eval_freq=0,
        wandb=WandBConfig(enable=False, mode="disabled"),
    )
    cfg.validate()
    set_seed(cfg.seed, accelerator=accelerator)
    create_dataset(run / "dataset")
    dataset = make_dataset(cfg)
    loader = training_loader(dataset, cfg)
    torch.cuda.reset_peak_memory_stats()
    policy = make_policy(cfg.policy, ds_meta=dataset.meta)
    if set(cfg.policy.input_features) != set(OBSERVATIONS) or cfg.policy.action_feature.shape != (8,):
        raise ValueError("Unexpected policy features")
    pre, post = make_pre_post_processors(cfg.policy, dataset_stats=dataset.meta.stats)
    optimizer, scheduler = make_optimizer_and_scheduler(cfg, policy)
    policy, optimizer = accelerator.prepare(policy, optimizer)
    initial = policy.model.action_head.weight.detach().clone()
    meters = {name: AverageMeter(name) for name in ("loss", "grad_norm", "update_s", "lr")}
    tracker = MetricsTracker(cfg.batch_size, dataset.num_frames, dataset.num_episodes, meters)
    history = []
    torch.cuda.synchronize()
    start = perf_counter()
    batches = iter(loader)
    for step in range(1, cfg.steps + 1):
        batch = next(batches)
        if batch["action_is_pad"].any() or batch["task"] != [TASK] * cfg.batch_size:
            raise ValueError("Invalid training sample")
        if not (
            batch[FRONT][:, 2].mean() > batch[FRONT][:, 0].mean()
            and batch[WRIST][:, 0].mean() > batch[WRIST][:, 2].mean()
        ):
            raise ValueError("Decoded camera views do not match synthetic patterns")
        inputs = pre(student_inputs(batch, training=True))
        tracker, losses = update_policy(
            tracker, policy, inputs, optimizer, cfg.optimizer.grad_clip_norm, accelerator, lr_scheduler=scheduler
        )
        record = dict(
            step=step, indices=batch["index"].tolist(), loss=tracker.loss.val, grad_norm=tracker.grad_norm.val, **losses
        )
        history.append(record)
        print(json.dumps(record, allow_nan=False), flush=True)
    torch.cuda.synchronize()
    train_s = perf_counter() - start
    peak = torch.cuda.max_memory_allocated() / 2**20
    reserved = torch.cuda.max_memory_reserved() / 2**20
    delta = (policy.model.action_head.weight.detach() - initial).abs().max().item()
    if not (np.isfinite(delta) and delta > 0):
        raise ValueError("ACT action head was not updated correctly")

    checkpoint = get_step_checkpoint_dir(cfg.output_dir, cfg.steps, cfg.steps)
    policy = accelerator.unwrap_model(policy)
    save_checkpoint(checkpoint, cfg.steps, cfg, policy, optimizer, scheduler, pre, post)
    model_dir = str(checkpoint / "pretrained_model")
    obs = {k: value[:1] for k, value in student_inputs(batch).items()}
    policy.reset()
    expected = post(policy.select_action(pre(obs))).cpu()
    loaded = get_policy_class("act").from_pretrained(model_dir, local_files_only=True)
    device = {"device": "cuda"}
    pre2, post2 = make_pre_post_processors(
        loaded.config,
        pretrained_path=model_dir,
        preprocessor_overrides={"device_processor": device, "rename_observations_processor": {"rename_map": {}}},
        postprocessor_overrides={"device_processor": device},
    )
    loaded.reset()
    actual = post2(loaded.select_action(pre2(obs))).cpu()
    if actual.shape != (1, 8) or not torch.isfinite(actual).all():
        raise ValueError("Invalid reloaded ACT action")
    torch.testing.assert_close(actual, expected)
    return dict(
        synthetic_only=True,
        python=sys.executable,
        gpu=torch.cuda.get_device_name(),
        versions={k: version(k) for k in ("lerobot", "torch", "torchvision", "av", "datasets", "accelerate")},
        seed=cfg.seed,
        steps=cfg.steps,
        batch_size=cfg.batch_size,
        chunk_size=CHUNK,
        checkpoint=model_dir,
        episodes=dataset.num_episodes,
        frames=dataset.num_frames,
        valid_windows=len(loader.sampler),
        terminal_padding_checked=CHUNK - 1,
        train_shapes={k: list(inputs[k].shape) for k in (WRIST, FRONT, STATE, "action", "action_is_pad")},
        history=history,
        train_s=train_s,
        peak_allocated_MiB=peak,
        peak_reserved_MiB=reserved,
        action_head_max_abs_change=delta,
        reload_max_abs_error=(actual - expected).abs().max().item(),
        reloaded_action=actual.tolist(),
    )


def main():
    start = perf_counter()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, help="New folder name under outputs/entry-level/us3/t027")
    args = parser.parse_args()
    if not args.run or Path(args.run).name != args.run or args.run == "..":
        parser.error("--run must be a single folder name")
    run = OUTPUT / args.run
    run.mkdir(parents=True, exist_ok=False)
    cache = (run / "cache").resolve()
    cache.mkdir()
    os.environ.update(
        HF_HUB_OFFLINE="1",
        HF_DATASETS_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        HF_HOME=str(cache / "hf"),
        TORCH_HOME=str(cache / "torch"),
        WANDB_MODE="disabled",
        TMP=str(cache),
        TEMP=str(cache),
        TMPDIR=str(cache),
    )
    result = train(run)
    result["elapsed_s"] = perf_counter() - start
    report = run / "result.json"
    report.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(report, result["checkpoint"], flush=True)


if __name__ == "__main__":
    main()
