"""Opt-in T040 evidence for teacher runs with automatic resets disabled.

The caller supplies the simultaneous three-block predicate after physics and before
reset. This observer never changes the scene, recorder, policy or T004 files.
"""

import json
import math
from pathlib import Path

from simulator import FRANKA_JOINT_NAMES
from simulator.utils.toy_blocks_clock import AttemptClock
from simulator.utils.toy_blocks_measurements import _key, _sample, _snapshot, _unpack


class TeacherMeasurements:
    """One run. Begin at each reset, observe every step, finish each environment once."""

    def __init__(self, run_id, physics_version, control_version, root=Path("outputs/teacher")):
        self.common = dict(run_id=run_id, physics_version=physics_version, control_version=control_version)
        if any(not isinstance(v, str) or not v.strip() for v in self.common.values()):
            raise ValueError("Expected a run ID and both versions")
        if run_id in (".", "..") or any(c in run_id for c in ("/", "\\", ":")):
            raise ValueError("run_id must be a single directory name")
        self.directory = Path(root) / run_id
        self.directory.mkdir(parents=True, exist_ok=False)
        self._active = {}
        self._cases = set()
        self._paths = {}
        self._round = -1
        self._exported = False

    def begin(self, env, round_id, cases):
        """Capture actual local reset states. Cases are in env_id order for this round."""
        if self._active or self._exported or type(round_id) is not int or round_id <= self._round:
            raise RuntimeError("Expected a new round after finishing all active attempts")
        if list(env.scene["robot"].joint_names) != list(FRANKA_JOINT_NAMES):
            raise ValueError("Unexpected Franka joint order")
        if len(cases) != env.num_envs or not cases or not all(isinstance(c, dict) for c in cases):
            raise ValueError("Provide one case per environment")
        keys = [(c.get("case_id"), c.get("repeat_id")) for c in cases]
        if not all(_key(v) for pair in keys for v in pair):
            raise ValueError("Missing case_id or repeat_id")
        if len(set(keys)) != len(keys) or self._cases.intersection(keys):
            raise ValueError("Duplicate case_id + repeat_id")
        state, ticks = _snapshot(env, env.num_envs)
        if any(ticks.tolist()):
            raise RuntimeError("Begin at the reset boundary before taking any actions")
        dt = float(env.step_dt)
        physics_dt = getattr(env, "physics_dt", None)
        if physics_dt is not None:
            physics_dt = float(physics_dt)
            if not math.isfinite(physics_dt) or physics_dt <= 0:
                raise ValueError("Invalid physics_dt_s")
            ratio = dt / physics_dt
            if not math.isfinite(ratio) or ratio < 1 or not math.isclose(ratio, round(ratio)):
                raise ValueError("Expected an integer number of physics steps per control step")
        rows = state.tolist()
        for e, row in enumerate(rows):
            if not all(map(math.isfinite, row)):
                raise ValueError(f"Non-finite reset state in environment {e}")
        for e, row in enumerate(rows):
            pos, vel, bodies = _unpack(row)
            case_id, repeat_id = keys[e]
            # Keep the raw quaternion for matching T004. The converter normalizes for T039.
            attempt = {
                **self.common,
                "round_id": round_id,
                "env_id": e,
                "case_id": case_id,
                "repeat_id": repeat_id,
                "trace_ref": f"round-{round_id:06d}-env-{e:04d}.json",
                "reset": {"joint_pos": pos, "joint_vel": vel, **bodies},
                "trace": [_sample(row, 0, dt, "reset")],
            }
            if physics_dt is not None:
                attempt["physics_dt_s"] = physics_dt
                attempt["physics_steps_per_control"] = round(ratio)
            self._active[e] = AttemptClock(dt), attempt
        self._physics_dt = physics_dt
        self._round = round_id
        self._cases.update(keys)
        self._batch = env.num_envs

    def after_step(self, env, actions, success):
        """Observe all active environments, including the first five steps before recording.

        Supply the applied [N, 8] commands and [N] goal flags (bool or None for
        unobserved). A hit latches the first time but does not end a demonstration.
        """
        if not self._active or env.num_envs != self._batch:
            raise RuntimeError("Expected a matching active teacher round")
        if actions.shape != (self._batch, 8):
            raise ValueError("Expected seven joint targets and one gripper command per environment")
        flags = success.tolist() if hasattr(success, "tolist") else success
        if (
            not isinstance(flags, (list, tuple))
            or len(flags) != self._batch
            or any(flag is not None and type(flag) is not bool for flag in flags)
        ):
            raise ValueError("Expected one boolean or missing observation per environment")
        if getattr(env, "physics_dt", None) != self._physics_dt:
            raise RuntimeError("physics_dt_s changed within a teacher round")
        state, ticks = _snapshot(env, self._batch)
        ticks = ticks.tolist()
        rows, commands = state.tolist(), actions.tolist()
        # Validate the whole tick before advancing any clock. Never join two resets.
        for e, (clock, _) in self._active.items():
            if type(ticks[e]) is not int or ticks[e] != clock.last + 1 or env.step_dt != clock.dt:
                raise RuntimeError(f"Missing or misaligned pre-reset sample in environment {e}")
            if not all(map(math.isfinite, rows[e])) or not all(map(math.isfinite, commands[e])):
                raise ValueError(f"Non-finite state or action in environment {e} at step {ticks[e]}")
        for e, (clock, attempt) in self._active.items():
            clock.observe(ticks[e], flags[e])
            sample = _sample(rows[e], ticks[e], clock.dt, "post_step", commands[e])
            sample["goal_met"] = flags[e]
            attempt["trace"].append(sample)

    def finish(self, env_id, interrupted=False):
        """Save this environment's last pre-reset state even when its peers continue."""
        if type(env_id) is not int or env_id not in self._active or type(interrupted) is not bool:
            raise ValueError("Expected an active environment and a boolean interruption flag")
        clock, attempt = self._active[env_id]
        if clock.last:
            attempt["trace"][-1]["phase"] = "pre_reset"
        attempt.update(clock.finish(clock.last, interrupted=interrupted))
        path = self.directory / attempt["trace_ref"]
        with path.open("x", encoding="utf-8") as f:
            json.dump(attempt, f, allow_nan=False)
        self._paths[self._round, env_id] = path
        del self._active[env_id]
        return attempt

    def export(self):
        """Stream attempts into the JSON list accepted by toy_blocks_teacher_batch --evidence."""
        if self._active or self._exported:
            raise RuntimeError("Export once after finishing all active attempts")
        target = self.directory / "evidence.json"
        with target.open("x", encoding="utf-8") as f:
            f.write("[")
            for i, key in enumerate(sorted(self._paths)):
                if i:
                    f.write(",\n")
                f.write(self._paths[key].read_text(encoding="utf-8"))
            f.write("]\n")
        self._exported = True
        return target
