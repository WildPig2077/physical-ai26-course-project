"""Train or fine-tune ACT on Advanced Level House Assembly LeRobot v3 datasets.

Architecture matches the Entry Level ACT checkpoint (ResNet18 backbone,
240x320 RGB bilinear resize for wrist + front cameras, 9D state -> 8D action,
chunk_size=100, bfloat16 AMP) so Entry Level weights can be loaded directly
via ``--init-checkpoint`` for transfer learning comparisons.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import random
import time
from importlib.metadata import version
from pathlib import Path

import av
import numpy as np
import pyarrow.parquet as pq
import torch
import torch.nn.functional as F
from lerobot.configs.types import FeatureType, PolicyFeature
from lerobot.policies.act.configuration_act import ACTConfig
from lerobot.policies.act.modeling_act import ACTPolicy
from safetensors.torch import load_file


def _stream_decode_to_memmap(
    video_paths: list[Path],
    total_frames: int,
    cache_path: Path,
    height: int = 240,
    width: int = 320,
    batch_size: int = 128,
) -> np.ndarray:
    """Stream-decode MP4 videos in small chunks directly into a disk-backed uint8 .npy memmap.

    Avoids stacking full-resolution 480x640 frames in host RAM (which would exceed 32 GB RAM
    on 50+ episodes). Reuses an existing valid cache file on subsequent runs.
    """
    if not video_paths or total_frames <= 0 or batch_size <= 0:
        raise ValueError("Expected video files, a positive frame count and batch size")
    # Equal frame counts do not identify a recording. Include the ordered video
    # content so two refills sharing a cache directory cannot silently swap RGB.
    source = hashlib.sha256()
    for video in video_paths:
        video_digest = hashlib.sha256()
        with video.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                video_digest.update(block)
        source.update(video_digest.digest())
    cache_path = cache_path.with_name(f"{cache_path.stem}_{source.hexdigest()}.npy")
    expected_shape = (total_frames, height, width, 3)
    if cache_path.is_file():
        mm = np.load(cache_path, mmap_mode="r")
        if mm.shape == expected_shape and mm.dtype == np.uint8:
            return mm
        del mm

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = cache_path.with_suffix(".tmp.npy")
    mm_out = np.lib.format.open_memmap(tmp_path, mode="w+", dtype=np.uint8, shape=expected_shape)
    cursor = 0
    buf: list[np.ndarray] = []

    def _flush(output: np.ndarray) -> None:
        nonlocal cursor
        if not buf:
            return
        arr = np.stack(buf, axis=0)
        if arr.shape[1] != height or arr.shape[2] != width:
            chunk = torch.from_numpy(arr).permute(0, 3, 1, 2).float()
            resized = F.interpolate(chunk, size=(height, width), mode="bilinear", align_corners=False)
            arr = resized.clamp(0, 255).round().to(torch.uint8).permute(0, 2, 3, 1).numpy()
        end = cursor + len(arr)
        if end > total_frames:
            raise ValueError(f"Video contains more than {total_frames} frames")
        output[cursor:end] = arr
        cursor = end
        buf.clear()

    for vp in video_paths:
        with av.open(str(vp)) as container:
            for frame in container.decode(video=0):
                buf.append(frame.to_ndarray(format="rgb24"))
                if len(buf) >= batch_size:
                    _flush(mm_out)
    _flush(mm_out)
    mm_out.flush()
    del mm_out
    if cursor != total_frames:
        raise ValueError(f"Video frame count mismatch: decoded={cursor}, expected={total_frames}")
    tmp_path.replace(cache_path)
    return np.load(cache_path, mmap_mode="r")


def load_lerobot_dataset(dataset_root: Path, cache_dir: Path, height: int = 240, width: int = 320) -> dict:
    """Load state, action, episode bounds, and memmapped resized wrist+front frames."""
    info = json.loads((dataset_root / "meta" / "info.json").read_text(encoding="utf-8"))
    ep_ids: list[int] = []
    frames: list[int] = []
    states_list: list[np.ndarray] = []
    actions_list: list[np.ndarray] = []

    for pf in sorted((dataset_root / "data").rglob("*.parquet")):
        tbl = pq.read_table(pf, columns=["episode_index", "frame_index", "observation.state", "action"])
        ep_ids.extend(tbl["episode_index"].to_pylist())
        frames.extend(tbl["frame_index"].to_pylist())
        states_list.append(np.asarray(tbl["observation.state"].to_pylist(), dtype=np.float32))
        actions_list.append(np.asarray(tbl["action"].to_pylist(), dtype=np.float32))

    if not states_list:
        raise ValueError("No episode data found")
    states = np.concatenate(states_list, axis=0)
    actions = np.concatenate(actions_list, axis=0)
    ep_arr = np.asarray(ep_ids, dtype=np.int64)
    n = len(states)
    if n == 0 or states.shape != (n, 9) or actions.shape != (n, 8):
        raise ValueError("Expected non-empty 9D observations and 8D actions")
    if not np.isfinite(states).all() or not np.isfinite(actions).all():
        raise ValueError("Non-finite training value")
    episode_start = np.r_[True, ep_arr[1:] != ep_arr[:-1]]
    if (np.any(np.diff(ep_arr) < 0) or np.any(np.asarray(frames)[episode_start] != 0)
            or np.any(np.diff(frames)[~episode_start[1:]] != 1)):
        raise ValueError("Episodes must have consecutive frames starting at zero, in recording order")

    wrist_vids = sorted((dataset_root / "videos" / "observation.images.wrist").rglob("*.mp4"))
    front_vids = sorted((dataset_root / "videos" / "observation.images.front").rglob("*.mp4"))
    wrist_frames = _stream_decode_to_memmap(wrist_vids, n, cache_dir / f"wrist_{height}x{width}.npy", height, width)
    front_frames = _stream_decode_to_memmap(front_vids, n, cache_dir / f"front_{height}x{width}.npy", height, width)

    # Compute per-frame episode end index (inclusive) so action chunks never cross episode boundaries
    unique_eps = np.unique(ep_arr)
    end_idx = np.empty(n, dtype=np.int64)
    for ep in unique_eps:
        idx = np.nonzero(ep_arr == ep)[0]
        end_idx[idx] = idx[-1]

    return {
        "info": info,
        "num_episodes": int(len(unique_eps)),
        "num_frames": int(n),
        "states": states,
        "actions": actions,
        "wrist": wrist_frames,
        "front": front_frames,
        "end_idx": end_idx,
    }


def build_act_policy(pretrained_resnet: bool, chunk_size: int, lr: float, lr_backbone: float) -> ACTPolicy:
    cfg = ACTConfig(
        device="cuda",
        input_features={
            "observation.state": PolicyFeature(FeatureType.STATE, (9,)),
            "observation.images.wrist": PolicyFeature(FeatureType.VISUAL, (3, 240, 320)),
            "observation.images.front": PolicyFeature(FeatureType.VISUAL, (3, 240, 320)),
        },
        output_features={"action": PolicyFeature(FeatureType.ACTION, (8,))},
        pretrained_backbone_weights="ResNet18_Weights.IMAGENET1K_V1" if pretrained_resnet else None,
        n_action_steps=1,
        chunk_size=chunk_size,
        temporal_ensemble_coeff=None,
        optimizer_lr=lr,
        optimizer_lr_backbone=lr_backbone,
        push_to_hub=False,
    )
    return ACTPolicy(cfg).cuda()


def main() -> None:
    parser = argparse.ArgumentParser(description="Train or fine-tune ACT on House Assembly.")
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--init-checkpoint", type=Path, default=None, help="Entry Level model.safetensors to fine-tune from.")
    parser.add_argument("--torch-home", type=Path, help="Optional override for PyTorch's model cache.")
    parser.add_argument("--cache-dir", type=Path, default=None, help="Directory for reusable resized uint8 memmap cache.")
    parser.add_argument("--steps", type=int, default=2000)
    parser.add_argument("--batch-size", type=int, default=12)
    parser.add_argument("--chunk-size", type=int, default=100)
    parser.add_argument("--lr", type=float, default=5e-5)
    parser.add_argument("--backbone-lr", type=float, default=1e-5)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--save-every", type=int, default=500)
    args = parser.parse_args()

    if args.torch_home is not None:
        os.environ["TORCH_HOME"] = str(args.torch_home)
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["WANDB_MODE"] = "disabled"

    t0 = time.perf_counter()
    torch.manual_seed(args.seed)
    np.random.seed(args.seed)
    random.seed(args.seed)
    torch.backends.cudnn.allow_tf32 = True
    torch.set_float32_matmul_precision("high")
    torch.set_num_threads(4)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = args.cache_dir if args.cache_dir is not None else (args.out_dir.parent / "_frame_cache" / args.dataset.name)
    data = load_lerobot_dataset(args.dataset, cache_dir=cache_dir)
    states = data["states"]
    actions = data["actions"]
    wrist = data["wrist"]
    front = data["front"]
    end_idx = data["end_idx"]

    q_mean = states.mean(axis=0)
    q_std = states.std(axis=0).clip(1e-6)
    a_mean = actions.mean(axis=0)
    a_std = actions.std(axis=0).clip(1e-6)
    np.savez(args.out_dir / "stats.npz", mean=q_mean, std=q_std, a_mean=a_mean, a_std=a_std)

    use_imagenet = args.init_checkpoint is None
    policy = build_act_policy(use_imagenet, args.chunk_size, args.lr, args.backbone_lr)
    init_sha256 = None
    if args.init_checkpoint is not None:
        init_sha256 = hashlib.sha256(args.init_checkpoint.read_bytes()).hexdigest()
        state_dict = load_file(str(args.init_checkpoint))
        missing, unexpected = policy.load_state_dict(state_dict, strict=True)
        assert not missing and not unexpected, f"Checkpoint mismatch: missing={missing}, unexpected={unexpected}"

    optim = torch.optim.AdamW(policy.get_optim_params(), lr=args.lr, weight_decay=1e-4, fused=True)
    warmup = max(1, min(80, args.steps // 10))
    sched = torch.optim.lr_scheduler.LambdaLR(
        optim,
        lambda i: min(1.0, (i + 1) / warmup) * (0.15 + 0.85 * (1.0 + math.cos(math.pi * i / args.steps)) / 2.0),
    )

    tq = torch.tensor((states - q_mean) / q_std, device="cuda")
    ta = torch.tensor((actions - a_mean) / a_std, device="cuda")
    t_end = torch.tensor(end_idx, device="cuda")
    offsets = torch.arange(args.chunk_size, device="cuda")
    img_mu = torch.tensor([0.485, 0.456, 0.406], device="cuda").view(1, 3, 1, 1)
    img_std = torch.tensor([0.229, 0.224, 0.225], device="cuda").view(1, 3, 1, 1)

    rng = np.random.default_rng(args.seed)
    torch.cuda.reset_peak_memory_stats()
    torch.cuda.synchronize()
    train_start = time.perf_counter()

    def _save(tag: str) -> None:
        policy.config.pretrained_backbone_weights = None
        policy.save_pretrained(args.out_dir / tag)

    policy.train()
    with (args.out_dir / "train.csv").open("w", newline="", encoding="utf-8") as log_f:
        writer = csv.writer(log_f)
        writer.writerow(["update", "elapsed_s", "loss", "l1_loss", "kld_loss", "grad_norm", "lr", "peak_mib"])
        for step in range(1, args.steps + 1):
            ids = rng.integers(0, len(states), size=args.batch_size)
            idx_t = torch.tensor(ids, device="cuda")
            w_t = (torch.from_numpy(np.array(wrist[ids], copy=True)).to("cuda").permute(0, 3, 1, 2).float() / 255.0 - img_mu) / img_std
            f_t = (torch.from_numpy(np.array(front[ids], copy=True)).to("cuda").permute(0, 3, 1, 2).float() / 255.0 - img_mu) / img_std
            ai = idx_t[:, None] + offsets
            lim = t_end[idx_t, None]
            batch = {
                "observation.state": tq[idx_t],
                "observation.images.wrist": w_t,
                "observation.images.front": f_t,
                "action": ta[torch.minimum(ai, lim)],
                "action_is_pad": ai > lim,
            }
            optim.zero_grad(set_to_none=True)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                loss, terms = policy(batch)
            loss.backward()
            gnorm = torch.nn.utils.clip_grad_norm_(policy.parameters(), 10.0, error_if_nonfinite=True)
            optim.step()
            sched.step()
            row = [
                step,
                round(time.perf_counter() - train_start, 3),
                float(loss.item()),
                float(terms["l1_loss"]),
                float(terms["kld_loss"]),
                float(gnorm.item()),
                float(optim.param_groups[0]["lr"]),
                round(torch.cuda.max_memory_allocated() / (1024**2), 2),
            ]
            writer.writerow(row)
            if step in (1, 10) or step % 100 == 0 or step == args.steps:
                log_f.flush()
                print(row, flush=True)
            if args.save_every > 0 and step < args.steps and step % args.save_every == 0:
                _save(f"model-{step}")

    torch.cuda.synchronize()
    train_s = time.perf_counter() - train_start
    policy.eval()
    _save("model")

    # Reload equivalence check
    model_file = args.out_dir / "model" / "model.safetensors"
    check_policy = build_act_policy(False, args.chunk_size, args.lr, args.backbone_lr).eval()
    check_policy.load_state_dict(load_file(str(model_file)), strict=True)
    with torch.inference_mode():
        w0 = (torch.from_numpy(np.array(wrist[:2], copy=True)).to("cuda").permute(0, 3, 1, 2).float() / 255.0 - img_mu) / img_std
        f0 = (torch.from_numpy(np.array(front[:2], copy=True)).to("cuda").permute(0, 3, 1, 2).float() / 255.0 - img_mu) / img_std
        probe = {"observation.state": tq[:2], "observation.images.wrist": w0, "observation.images.front": f0}
        out1 = policy.predict_action_chunk(probe)
        out2 = check_policy.predict_action_chunk(probe)
        max_reload_diff = float((out1 - out2).abs().max().item())
        assert max_reload_diff < 1e-5, f"Reload mismatch: {max_reload_diff}"

    meta = {
        "dataset": str(args.dataset),
        "num_episodes": data["num_episodes"],
        "num_frames": data["num_frames"],
        "init_mode": "entry_level_finetune" if args.init_checkpoint else "from_scratch_imagenet",
        "init_checkpoint": str(args.init_checkpoint) if args.init_checkpoint else None,
        "init_checkpoint_sha256": init_sha256,
        "seed": args.seed,
        "steps": args.steps,
        "batch_size": args.batch_size,
        "chunk_size": args.chunk_size,
        "lr": args.lr,
        "backbone_lr": args.backbone_lr,
        "amp": "bfloat16",
        "torch": torch.__version__,
        "lerobot": version("lerobot"),
        "device": torch.cuda.get_device_name(0),
        "model_params": sum(p.numel() for p in policy.parameters()),
        "train_s": round(train_s, 3),
        "total_s": round(time.perf_counter() - t0, 3),
        "peak_allocated_mib": round(torch.cuda.max_memory_allocated() / (1024**2), 2),
        "peak_reserved_mib": round(torch.cuda.max_memory_reserved() / (1024**2), 2),
        "max_reload_diff": max_reload_diff,
        "model_sha256": hashlib.sha256(model_file.read_bytes()).hexdigest(),
    }
    (args.out_dir / "training.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(meta, indent=2), flush=True)


if __name__ == "__main__":
    main()
