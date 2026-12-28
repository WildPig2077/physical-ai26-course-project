"""Optional Toy Blocks rollout evidence. All observations here are for analysis only."""

from __future__ import annotations

import json
import math
from pathlib import Path

import torch

from simulator import FRANKA_JOINT_NAMES

OBJECTS = ("green_block", "blue_block", "red_block", "storage_box")


def _key(value):
    return (type(value) is int and value >= 0) or (isinstance(value, str) and bool(value.strip()))


def _snapshot(env, batch):
    """Copy live buffers together. No view into a tensor that Isaac Lab can reset."""
    scene = env.scene
    robot = scene["robot"].data
    objects = [scene[name].data.root_state_w[:batch] for name in OBJECTS]
    values = torch.cat([robot.joint_pos[:batch], robot.joint_vel[:batch], *objects], dim=1)
    bodies = values[:, 18:].view(batch, len(OBJECTS), 13)
    bodies[:, :, :3] -= scene.env_origins[:batch, None, :]
    return values, env.episode_length_buf[:batch].clone()


def _unpack(row):
    pos, vel = row[:9], row[9:18]
    bodies = {name: row[18 + 13 * i : 31 + 13 * i] for i, name in enumerate(OBJECTS)}
    return pos, vel, bodies


def _pairing_state(state):
    """Keep the measured state in trace[0]. Only canonicalize rounded reset orientations for T039."""
    rotation = state[3:7]
    norm = math.hypot(*rotation)
    # The task rounds components to e.g. 0.707. Four errors of at most 0.0005
    # have a combined norm <= 0.001. Leave larger errors invalid for T039.
    if abs(norm - 1.0) <= 0.001:
        return state[:3] + [x / norm for x in rotation] + state[7:]
    return state


def _sample(row, step, dt, phase, action=None):
    pos, vel, bodies = _unpack(row)
    return {
        "step": step,
        "sim_time_s": step * dt,
        "phase": phase,
        "joint_pos": pos[:7],
        "joint_vel": vel[:7],
        "finger_pos": pos[7:],
        "finger_vel": vel[7:],
        "objects": {name: state[:7] for name, state in bodies.items()},
        # Root velocities in world axes (m/s then rad/s). Keep the v1 pose layout.
        "object_velocities": {name: state[7:] for name, state in bodies.items()},
        "action": action,
    }


class RolloutMeasurements:
    """One finite, opt-in run. Case labels never change the task or its initial state."""

    def __init__(self, plan_path, planned, root=Path("outputs/rollout")):
        plan = json.loads(Path(plan_path).read_text(encoding="utf-8-sig"))
        if not isinstance(plan, dict):
            raise ValueError("Expected a JSON object for the rollout plan")
        for field in ("run_id", "physics_version", "control_version"):
            if not isinstance(plan.get(field), str) or not plan[field].strip():
                raise ValueError(f"Missing {field} in rollout plan")
        run = plan["run_id"]
        if run in (".", "..") or any(c in run for c in ("/", "\\", ":")):
            raise ValueError("run_id must be a single directory name")
        self.cases = plan.get("cases")
        if planned <= 0 or not isinstance(self.cases, list) or len(self.cases) != planned:
            raise ValueError("Provide one case per episode and a positive --eval_rounds")
        keys = set()
        for case in self.cases:
            if not isinstance(case, dict):
                raise ValueError("Expected one JSON object per case")
            key = (case.get("case_id"), case.get("repeat_id"))
            if not all(map(_key, key)) or key in keys:
                raise ValueError("Missing or duplicate case_id + repeat_id")
            keys.add(key)
        self.common = {k: plan[k] for k in ("run_id", "physics_version", "control_version")}
        self.directory = Path(root) / run
        self.directory.mkdir(parents=True, exist_ok=False)
        self.attempts = []
        self.paths = []
        self.pending = None

    def install(self, env):
        """Observe the pre-reset callback without enabling dataset export or extra observation passes."""
        from isaaclab.managers import RecorderManager

        if env.recorder_manager.active_terms:
            raise ValueError("Rollout measurements require the normal disabled rollout recorder")
        if set(env.termination_manager.active_terms) != {"success", "time_out"}:
            raise ValueError("Expected Toy Blocks success and time_out termination terms")
        if not 0 < env.cfg.episode_length_s <= 60:
            raise ValueError("T039 requires a positive time limit of at most 60 seconds")
        if list(env.scene["robot"].joint_names) != list(FRANKA_JOINT_NAMES):
            raise ValueError("Unexpected Franka joint order")
        measurements = self

        class PreResetRecorder(RecorderManager):
            def record_pre_reset(self, env_ids, force_export_or_skip=None):
                if measurements.attempts:
                    measurements.before_reset(env, env_ids)
                super().record_pre_reset(env_ids, force_export_or_skip)

        # As in the original rollout, there are zero active recording terms.
        env.recorder_manager = PreResetRecorder(None, env)

    def begin(self, env, first, factors, instructions):
        """Latch step zero, after the round's actual reset and before its first action."""
        batch = len(factors)
        if self.attempts or first != len(self.paths) or first + batch > len(self.cases):
            raise RuntimeError("Unexpected episode sequence")
        state, clock = _snapshot(env, batch)
        if any(clock.tolist()):
            raise RuntimeError("Round must begin at the reset boundary")
        self.dt = float(env.step_dt)
        self.step = 0
        for e, row in enumerate(state.tolist()):
            episode = first + e
            case = self.cases[episode]
            pos, vel, bodies = _unpack(row)
            self.attempts.append(
                {
                    **self.common,
                    "episode": episode,
                    "env_id": e,
                    "case_id": case["case_id"],
                    "repeat_id": case["repeat_id"],
                    "lighting": factors[e].get("lighting"),
                    "instruction": instructions[e] if isinstance(instructions, list) else instructions,
                    "reset": {
                        "joint_pos": pos,
                        "joint_vel": vel,
                        **{name: _pairing_state(body) for name, body in bodies.items()},
                    },
                    "start_step": 0,
                    "step_dt_s": self.dt,
                    "first_success_step": None,
                    "trace_ref": f"episode-{episode:06d}.json",
                    "trace": [_sample(row, 0, self.dt, "reset")],
                }
            )

    def before_reset(self, env, env_ids):
        # Isaac Lab resets all affected ids together, between scene.update() and step()'s return.
        self.pending = (set(map(int, env_ids.tolist())), _snapshot(env, len(self.attempts)))

    def after_step(self, env, actions, terminated, timeouts):
        batch = len(self.attempts)
        if actions.shape != (env.num_envs, 8):
            raise ValueError("Expected seven joint targets and one gripper command per environment")
        self.step += 1
        if self.pending is None:
            ids, snapshot = set(), _snapshot(env, batch)
        else:
            ids, snapshot = self.pending
            self.pending = None
        state, clock = snapshot
        flags = torch.stack((terminated[:batch], timeouts[:batch]), dim=1).tolist()
        commands = actions[:batch].tolist()
        for e, (row, tick, flags_e) in enumerate(zip(state.tolist(), clock.tolist(), flags)):
            attempt = self.attempts[e]
            if "end_step" in attempt:
                continue
            success, timeout = flags_e
            done = success or timeout
            if tick != self.step or done != (e in ids):
                raise RuntimeError(f"Invalid pre-reset sample in environment {e} at step {self.step}")
            phase = "pre_reset" if done else "post_step"
            attempt["trace"].append(_sample(row, self.step, self.dt, phase, commands[e]))
            if done:
                attempt["end_step"] = self.step
                attempt["first_success_step"] = self.step if success else None
                attempt["attempt_status"] = "succeeded" if success else "failed"
                attempt["end_reason"] = "success" if success else "timeout"
                attempt["timeout_at_end"] = bool(timeout)

    def finish(self, env_id, status):
        """Persist one attempt and return its small v1 log extension."""
        attempt = self.attempts[env_id]
        if "end_step" not in attempt:
            attempt.update(end_step=self.step, attempt_status="aborted", end_reason="interrupted")
        if status != attempt["attempt_status"] or attempt["episode"] != len(self.paths):
            raise RuntimeError("Measurement and rollout log disagree")
        path = self.directory / attempt["trace_ref"]
        with path.open("x", encoding="utf-8") as f:
            json.dump(attempt, f, allow_nan=False)
        self.paths.append(path)
        if env_id == len(self.attempts) - 1:
            self.attempts.clear()
        return {
            k: attempt[k]
            for k in (
                "run_id",
                "case_id",
                "repeat_id",
                "env_id",
                "step_dt_s",
                "start_step",
                "first_success_step",
                "end_step",
                "trace_ref",
            )
        }

    def export(self):
        """Stream complete attempts into T039's standalone input, including unlogged slots in R."""
        if self.attempts:
            raise RuntimeError("Finish the current round first")
        target = self.directory / "batch.json"
        with target.open("x", encoding="utf-8") as f:
            f.write('{"planned": %d, "attempts": [' % len(self.cases))
            for i, path in enumerate(self.paths):
                if i:
                    f.write(",\n")
                f.write(path.read_text(encoding="utf-8"))
            f.write("]}\n")
        return target
