"""
References: https://github.com/LightwheelAI/leisaac
Unified data generation script using state machines.

Selects the state machine for --task and runs --num_demos episodes. The task's
reset events randomize the object positions at the start of every episode.

With --num_envs N, the N envs run one episode each per round, in lockstep
(the state machine steps all envs together and the round ends when it is
done). Each env's episode is judged and recorded on its own: a round records
the envs that succeeded. --num_demos counts episodes over all envs and is
rounded up to whole rounds.

Usage:
    python scripts/datagen/generate.py \
        --task HCIS-CupStacking-SingleArm-v0 --num_demos 10 \
        --num_envs 1 --device cuda --enable_cameras \
        --record --use_lerobot_recorder --lerobot_dataset_repo_id <hf_user>/cup_stacking
"""

import multiprocessing

if multiprocessing.get_start_method() != "spawn":
    multiprocessing.set_start_method("spawn", force=True)

import argparse
import json
import os
import signal
import sys
import time
import traceback
from pathlib import Path

from isaaclab.app import AppLauncher

parser = argparse.ArgumentParser(description="State machine data generation for LeIsaac tasks.")
parser.add_argument("--num_envs", type=int, default=1, help="Number of environments to simulate.")
parser.add_argument("--task", type=str, required=True, help="Name of the task.")
parser.add_argument("--seed", type=int, default=None, help="Seed for the environment.")
parser.add_argument("--record", action="store_true", help="Whether to enable record function.")
parser.add_argument("--step_hz", type=int, default=60, help="Environment stepping rate in Hz.")
parser.add_argument(
    "--dataset_file", type=str, default="./datasets/dataset.hdf5", help="File path to export recorded demos."
)
parser.add_argument("--resume", action="store_true", help="Whether to resume recording in the existing dataset file.")
parser.add_argument(
    "--num_demos",
    type=int,
    default=0,
    help="Number of episodes to run (successful or not).",
)
parser.add_argument(
    "--audit_toy_blocks", action="store_true",
    help="Print old vs box-frame success masks for each toy-blocks round, before reset.",
)
parser.add_argument("--quality", action="store_true", help="Whether to enable quality render mode.")
parser.add_argument("--use_lerobot_recorder", action="store_true", help="Whether to use lerobot recorder.")
parser.add_argument(
    "--attempt-log-dir",
    type=Path,
    default=None,
    help="Write Toy Blocks LeRobot attempt records in a new batch directory named for its run_id.",
)
parser.add_argument("--lerobot_dataset_repo_id", type=str, default=None, help="Lerobot Dataset repository ID.")
parser.add_argument("--lerobot_dataset_fps", type=int, default=60, help="Lerobot Dataset frames per second (one frame per env.step at 60 Hz).")

parser.add_argument("--pose-log-dir", type=Path, default=None,
                    help="New dataset-external directory for per-step Toy Blocks poses and camera timing.")
AppLauncher.add_app_launcher_args(parser)
args_cli = parser.parse_args()
if args_cli.pose_log_dir is not None:
    if not args_cli.task or not args_cli.task.startswith("HCIS-ToyBlocksCollection-"):
        parser.error("--pose-log-dir currently supports registered Toy Blocks tasks only")
    if not (args_cli.record and args_cli.use_lerobot_recorder and args_cli.enable_cameras):
        parser.error("--pose-log-dir requires --record --use_lerobot_recorder --enable_cameras")
    if (args_cli.pose_log_dir / "manifest.json").exists():
        parser.error("Pose records already exist; choose a new --pose-log-dir")
if args_cli.attempt_log_dir is not None and any(
    (args_cli.attempt_log_dir / name).exists() for name in ("batch.json", "attempts.csv", "scenes.jsonl")
):
    parser.exit(1, f"Attempt records already exist: {args_cli.attempt_log_dir}\n")

app_launcher_args = vars(args_cli)
app_launcher = AppLauncher(app_launcher_args)
simulation_app = app_launcher.app

import gymnasium as gym
import simulator.tasks  # noqa: F401
import torch
from isaaclab.envs import DirectRLEnv, ManagerBasedRLEnv
from isaaclab.managers import DatasetExportMode, TerminationTermCfg
from isaaclab_tasks.utils import parse_env_cfg
from leisaac.enhance.managers import EnhanceDatasetExportMode, StreamingRecorderManager

from simulator.datagen.state_machine.cup_stacking import CupStackingStateMachine
from simulator.datagen.state_machine.cutlery_arrangement import CutleryArrangementStateMachine
from simulator.datagen.state_machine.toy_blocks_collection import ToyBlocksCollectionStateMachine
from simulator.utils.attempt_log import AttemptLog
from simulator.utils.rollout_log import asset_pose, start_factors

# Maps gym task id → (StateMachineClass, device_type)
TASK_REGISTRY = {
    "HCIS-CupStacking-SingleArm-v0": (CupStackingStateMachine, "keyboard"),
    "HCIS-ToyBlocksCollection-SingleArm-v0": (ToyBlocksCollectionStateMachine, "keyboard"),
    "HCIS-ToyBlocksCollection-BridgeCompound-SingleArm-v0": (ToyBlocksCollectionStateMachine, "keyboard"),
    "HCIS-CutleryArrangement-SingleArm-v0": (CutleryArrangementStateMachine, "keyboard"),
}

class RateLimiter:
    """Convenience class for enforcing rates in loops."""

    def __init__(self, hz):
        self.hz = hz
        self.last_time = time.time()
        self.sleep_duration = 1.0 / hz
        self.render_period = min(0.0166, self.sleep_duration)

    def sleep(self, env):
        """Attempt to sleep at the specified rate in hz."""
        next_wakeup_time = self.last_time + self.sleep_duration
        while time.time() < next_wakeup_time:
            time.sleep(self.render_period)
            env.sim.render()

        self.last_time = self.last_time + self.sleep_duration

        # detect time jumping forwards (e.g. loop is too slow)
        if self.last_time < time.time():
            while self.last_time < time.time():
                self.last_time += self.sleep_duration


def auto_terminate(env: ManagerBasedRLEnv | DirectRLEnv, success: bool | torch.Tensor):
    """Set the success term the recorder reads at the next reset: one bool for every env, or a (num_envs,) mask."""
    if isinstance(success, torch.Tensor):
        mask = success.to(device=env.device, dtype=torch.bool).clone()
    else:
        mask = torch.full((env.num_envs,), bool(success), dtype=torch.bool, device=env.device)
    if hasattr(env, "termination_manager"):
        if "success" not in env.termination_manager.active_terms:
            return  # not recording: success term was removed in the env cfg
        env.termination_manager.set_term_cfg("success", TerminationTermCfg(func=lambda env: mask))
        env.termination_manager.compute()
    elif hasattr(env, "_get_dones"):
        env.cfg.return_success_status = bool(mask.all().item())


def _configure_env_cfg(env_cfg, args_cli, is_direct_env, output_dir, output_file_name):
    """Configure termination and recorder settings on env_cfg."""
    if is_direct_env:
        env_cfg.never_time_out = True
        env_cfg.auto_terminate = True
    else:
        if hasattr(env_cfg.terminations, "time_out"):
            env_cfg.terminations.time_out = None
        if hasattr(env_cfg.terminations, "success"):
            env_cfg.terminations.success = None

    if args_cli.record:
        if args_cli.use_lerobot_recorder:
            if args_cli.resume:
                env_cfg.recorders.dataset_export_mode = EnhanceDatasetExportMode.EXPORT_SUCCEEDED_ONLY_RESUME
            else:
                env_cfg.recorders.dataset_export_mode = DatasetExportMode.EXPORT_SUCCEEDED_ONLY
        else:
            if args_cli.resume:
                env_cfg.recorders.dataset_export_mode = EnhanceDatasetExportMode.EXPORT_ALL_RESUME
                assert os.path.exists(
                    args_cli.dataset_file
                ), "the dataset file does not exist, please don't use '--resume' if you want to record a new dataset"
            else:
                env_cfg.recorders.dataset_export_mode = DatasetExportMode.EXPORT_ALL
                assert not os.path.exists(
                    args_cli.dataset_file
                ), "the dataset file already exists, please use '--resume' to resume recording"
        env_cfg.recorders.dataset_export_dir_path = output_dir
        env_cfg.recorders.dataset_filename = output_file_name
        if is_direct_env:
            env_cfg.return_success_status = False
        else:
            if not hasattr(env_cfg.terminations, "success"):
                setattr(env_cfg.terminations, "success", None)
            env_cfg.terminations.success = TerminationTermCfg(
                func=lambda env: torch.zeros(env.num_envs, dtype=torch.bool, device=env.device)
            )
    else:
        env_cfg.recorders = None


def _replace_recorder_manager(env, env_cfg, args_cli):
    """Replace the default recorder manager with streaming or lerobot recorder."""
    del env.recorder_manager
    if args_cli.use_lerobot_recorder:
        from leisaac.enhance.datasets.lerobot_dataset_handler import LeRobotDatasetCfg
        from simulator.utils.lerobot_recorder import LeRobotRecorderManager

        dataset_cfg = LeRobotDatasetCfg(
            repo_id=args_cli.lerobot_dataset_repo_id,
            fps=args_cli.lerobot_dataset_fps,
        )
        env.recorder_manager = LeRobotRecorderManager(env_cfg.recorders, dataset_cfg, env)
        if getattr(args_cli, "pose_log_dir", None) is not None:
            env.recorder_manager.enable_pose_logging(args_cli.pose_log_dir)
    else:
        env.recorder_manager = StreamingRecorderManager(env_cfg.recorders, env)
        env.recorder_manager.flush_steps = 100
        env.recorder_manager.compression = "lzf"


# z below which a task object is considered to have fallen off the table.
# Objects sit at object_z ≈ 0.05; anything under the table surface trips this.
_FALL_THRESHOLD_Z: float = 0.0


def _fallen_environments(env, object_names, z_threshold: float) -> set[int]:
    """Find the environments that triggered an early stop of the shared round."""
    mask = torch.zeros(env.num_envs, dtype=torch.bool, device=env.device)
    for name in object_names:
        try:
            obj = env.scene[name]
        except KeyError:
            continue
        mask |= obj.data.root_pos_w[:, 2] < z_threshold
    return set(mask.nonzero().flatten().tolist())


def _reset_scenes(env) -> list[dict]:
    scene = env.scene
    names = env.cfg.tracked_object_names
    robot = scene["robot"].data
    factors = start_factors(scene, env.cfg, range(env.num_envs))
    return [
        {
            "step": 0,
            "env_origin_world_m": scene.env_origins[env_id].tolist(),
            "objects": {
                name: {
                    **asset_pose(scene, name, env_id),
                    "linear_velocity_m_s": scene[name].data.root_lin_vel_w[env_id].tolist(),
                    "angular_velocity_rad_s": scene[name].data.root_ang_vel_w[env_id].tolist(),
                }
                for name in names
            },
            "storage_box": asset_pose(scene, "storage_box", env_id),
            "robot": {
                "joint_names": list(scene["robot"].joint_names),
                "joint_pos": robot.joint_pos[env_id].tolist(),
                "joint_vel": robot.joint_vel[env_id].tolist(),
            },
            "lighting": factors[env_id].get("lighting", {}),
            "instruction": env.cfg.task_text(env, env_id),
        }
        for env_id in range(env.num_envs)
    ]


def _on_episode_done(
    env,
    sm,
    args_cli,
    episodes,
    next_episode_idx,
    resume_recorded_demo_count,
    current_recorded_demo_count,
    start_record_state,
    attempt_log,
    round_step,
    stage,
    fallen_envs,
):
    """Handle end-of-episode logic.

    Returns (next_episode_idx, current_recorded_demo_count, start_record_state, should_break,
    success per env as a list of bools).
    """
    total_episodes = len(episodes)

    judgement_error = None
    try:
        success_mask = sm.success_mask(env).bool()
    except Exception as e:
        judgement_error = f"{type(e).__name__}: {e}"
        print("Success check failed:", e)
        success_mask = torch.zeros(env.num_envs, dtype=torch.bool, device=env.device)
    else:
        if args_cli.audit_toy_blocks:
            audit = sm.audit_success(env, success_mask)
            print("[toy-blocks-audit]", json.dumps({"first_attempt": next_episode_idx, **audit}))
    successes = success_mask.tolist()
    success = any(successes)
    if attempt_log is not None:
        attempt_log.finish_round(
            round_step, successes if judgement_error is None else None, fallen_envs, stage, judgement_error,
        )

    if env.num_envs == 1:
        print("Episode success!" if success else "Episode failed!")
    else:
        print(f"Round done: {sum(successes)}/{env.num_envs} envs succeeded "
              f"(envs {[i for i, ok in enumerate(successes) if ok]}).")

    if start_record_state:
        if args_cli.record:
            print("Stop Recording!!!")
        start_record_state = False

    if args_cli.record and success:
        auto_terminate(env, success_mask)
        current_recorded_demo_count += sum(successes)
    else:
        auto_terminate(env, False)

    if (
        args_cli.record
        and env.recorder_manager.exported_successful_episode_count + resume_recorded_demo_count
        > current_recorded_demo_count
    ):
        current_recorded_demo_count = (
            env.recorder_manager.exported_successful_episode_count + resume_recorded_demo_count
        )
        print(f"Recorded {current_recorded_demo_count} successful demonstrations.")

    # RecorderManager exports the episode from its pre-reset hook.  In
    # particular, LeRobotRecorderManager.finalize() only finalizes the dataset
    # writer; it does not export an episode that never reached reset.  Always
    # reset here, including after the final attempt, so the final successful
    # episode is flushed to parquet/video before leaving the loop.
    env.reset()
    sm.reset()
    auto_terminate(env, False)

    # This round ran episodes next_episode_idx .. next_episode_idx + num_envs - 1.
    if next_episode_idx + env.num_envs - 1 >= total_episodes:
        print(f"Completed all {total_episodes} episodes. Exiting the app.")
        return next_episode_idx, current_recorded_demo_count, start_record_state, True, successes

    next_episode_idx += env.num_envs

    return next_episode_idx, current_recorded_demo_count, start_record_state, False, successes


def main():
    """Run a state machine in a LeIsaac manipulation environment."""
    task_name = args_cli.task
    if task_name not in TASK_REGISTRY:
        raise ValueError(
            f"Task '{task_name}' is not registered in TASK_REGISTRY.\nAvailable tasks: {list(TASK_REGISTRY.keys())}"
        )
    SMClass, device = TASK_REGISTRY[task_name]
    if args_cli.audit_toy_blocks and not issubclass(SMClass, ToyBlocksCollectionStateMachine):
        raise ValueError("--audit_toy_blocks requires a toy-blocks task.")

    if args_cli.attempt_log_dir is not None and not (
        args_cli.record and args_cli.use_lerobot_recorder and issubclass(SMClass, ToyBlocksCollectionStateMachine)
    ):
        raise ValueError("--attempt-log-dir requires a Toy Blocks task with --record --use_lerobot_recorder")

    output_dir = os.path.dirname(args_cli.dataset_file)
    output_file_name = os.path.splitext(os.path.basename(args_cli.dataset_file))[0]
    if output_dir and not os.path.exists(output_dir):
        os.makedirs(output_dir)

    env_cfg = parse_env_cfg(task_name, device=args_cli.device, num_envs=args_cli.num_envs)
    # Same action space, gravity and gripper settings as scripts/rollout.py.
    env_cfg.use_teleop_device(device)
    env_cfg.seed = args_cli.seed if args_cli.seed is not None else int(time.time())

    if args_cli.num_demos <= 0:
        raise ValueError("--num_demos must be greater than 0.")
    episodes = list(range(args_cli.num_demos))

    is_direct_env = "Direct" in task_name
    _configure_env_cfg(env_cfg, args_cli, is_direct_env, output_dir, output_file_name)

    if args_cli.pose_log_dir is not None:
        # Query accurate wrist extrinsics on each existing sensor update; no extra renders.
        for camera in (env_cfg.scene.front, env_cfg.scene.wrist):
            camera.update_latest_camera_pose = True
    env: ManagerBasedRLEnv | DirectRLEnv = gym.make(task_name, cfg=env_cfg).unwrapped

    if args_cli.record:
        _replace_recorder_manager(env, env_cfg, args_cli)

    rate_limiter = RateLimiter(args_cli.step_hz)

    if hasattr(env, "initialize"):
        env.initialize()

    # one-time state machine setup (e.g. FK calibration)
    sm = SMClass()
    sm.setup(env)
    env.reset()
    sm.reset()

    fall_check_object_names = tuple(getattr(sm, "task_object_names", ()))

    resume_recorded_demo_count = 0
    if args_cli.record and args_cli.resume:
        resume_recorded_demo_count = env.recorder_manager._dataset_file_handler.get_num_episodes()
        print(f"Resume recording from existing dataset file with {resume_recorded_demo_count} demonstrations.")
    current_recorded_demo_count = resume_recorded_demo_count

    next_episode_idx = min(resume_recorded_demo_count, len(episodes))
    if next_episode_idx >= len(episodes):
        print(f"Resume count {next_episode_idx} ≥ total episodes {len(episodes)}; nothing to do.")
        env.close()
        return
    next_episode_idx += 1

    start_record_state = False
    interrupted = False

    def signal_handler(signum, frame):
        """Handle SIGINT (Ctrl+C) signal."""
        nonlocal interrupted
        interrupted = True
        print("\n[INFO] KeyboardInterrupt (Ctrl+C) detected. Cleaning up resources...")

    original_sigint_handler = signal.signal(signal.SIGINT, signal_handler)
    cnt = 1
    success_ID = []
    attempt_log = None
    round_step = 0
    stage = None
    fallen_envs = set()
    stop_reason = "application_closed"
    try:
        if args_cli.attempt_log_dir is not None:
            dataset = env.recorder_manager._dataset_file_handler._lerobot_dataset
            attempt_log = AttemptLog(
                args_cli.attempt_log_dir,
                {
                    "task_id": task_name,
                    "teacher": SMClass.__name__,
                    "seed": env_cfg.seed,
                    "num_envs": env.num_envs,
                    "step_dt_s": env.step_dt,
                    "physics_dt_s": env.physics_dt,
                    "source_path": str(Path(__file__).resolve()),
                    "dataset_ref": str(dataset.root.resolve()),
                    "dataset_repo_id": args_cli.lerobot_dataset_repo_id,
                    "previous_episode_count": dataset.meta.total_episodes,
                    "argv": sys.argv,
                },
            )
            env.recorder_manager.attempt_log = attempt_log
        while simulation_app.is_running() and not simulation_app.is_exiting() and not interrupted:
            with torch.inference_mode():
                if sm.is_episode_done:
                    (
                        next_episode_idx,
                        current_recorded_demo_count,
                        start_record_state,
                        should_break,
                        successes,
                    ) = _on_episode_done(
                        env,
                        sm,
                        args_cli,
                        episodes,
                        next_episode_idx,
                        resume_recorded_demo_count,
                        current_recorded_demo_count,
                        start_record_state,
                        attempt_log,
                        round_step,
                        stage,
                        fallen_envs,
                    )
                    records = attempt_log.current() if attempt_log is not None else None
                    for env_id, success in enumerate(successes):
                        if records is not None:
                            record = records[env_id]
                            print(f"[Data Usage] {cnt}: task={record['attempt_status']}, "
                                  f"end_judgement={record['sm_result']}, end_reason={record['end_reason']}.")
                        elif success:
                            print(f"\033[92m[Data Usage]{cnt}/{len(episodes)} success.\033[0m")
                        else:
                            print(f"\033[91m[Data Usage]{cnt}/{len(episodes)} fail.\033[0m")
                        if success:
                            success_ID.append(cnt)
                        cnt += 1
                    if should_break:
                        break
                else:
                    if not start_record_state:
                        if attempt_log is not None:
                            attempt_log.start_round(_reset_scenes(env))
                        round_step = 0
                        stage = None
                        fallen_envs = set()
                        if args_cli.record:
                            print("Start Recording!!!")
                        start_record_state = True

                    sm.pre_step(env)
                    if attempt_log is not None:
                        stage = sm._event
                    actions = sm.get_action(env)
                    env.step(actions)
                    round_step += 1
                    sm.advance()

                    if fall_check_object_names:
                        fallen_envs = _fallen_environments(env, fall_check_object_names, _FALL_THRESHOLD_Z)
                    if fallen_envs:
                        print(
                            "[INFO] Task object fell off the table; aborting this "
                            "episode and skipping to next."
                        )
                        sm._episode_done = True

                if rate_limiter:
                    rate_limiter.sleep(env)

            if interrupted:
                break
    except KeyboardInterrupt:
        stop_reason = "manual_stop"
        raise
    except Exception as e:
        stop_reason = f"exception: {type(e).__name__}: {e}"
        if args_cli.attempt_log_dir is not None:
            raise
        print(f"\n[ERROR] An error occurred: {e}\n")
        traceback.print_exc()
        print("[INFO] Cleaning up resources...")
    finally:
        signal.signal(signal.SIGINT, original_sigint_handler)
        try:
            try:
                if attempt_log is not None:
                    if interrupted and stop_reason == "application_closed":
                        stop_reason = "manual_stop"
                    attempt_log.abort_unfinished_round(round_step, stop_reason, stage)
            finally:
                if args_cli.record and hasattr(env.recorder_manager, "finalize"):
                    try:
                        env.recorder_manager.finalize()
                    except Exception as exc:
                        if attempt_log is not None:
                            attempt_log.finalize_failed(str(exc))
                        raise
        finally:
            env.close()

    print(f"Successful end judgements: {success_ID}")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        # Kit shutdown can terminate the process with code 0 on Windows.
        # The recorder and environment have already been closed when possible.
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    else:
        simulation_app.close()
