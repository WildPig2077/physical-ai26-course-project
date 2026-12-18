"""Single-environment diagnostics for paired bridge experiments, without recording demos."""

import json

OBJECTS = ("green_block", "blue_block", "red_block", "storage_box")
PHASES = ("hover", "approach", "close", "lift", "transfer", "lower", "release")


def poses(env):
    return {name: env.scene[name].data.root_link_pose_w[0].tolist() for name in OBJECTS}


def physics(view):
    return {
        "mass": view.get_masses()[0].tolist(),
        "com": view.get_coms()[0].tolist(),
        "inertia": view.get_inertias()[0].tolist(),
        "materials": view.get_material_properties()[0].tolist(),
    }


class BridgeProbe:
    def __init__(self, task, seed, term):
        self.task = task
        self.seed = seed
        self.term = term
        self.active = False

    def start(self, env, sm, attempt):
        self.active = True
        self.row = dict(task=self.task, seed=self.seed, attempt=attempt, initial=poses(env),
                        grasp_xy=sm.grasp_xy_offsets["green_block"], phases={})
        self.row["physics"] = {name: physics(env.scene[name].root_physx_view) for name in OBJECTS}

    def after_step(self, env, sm):
        # Sample after a phase's last action, before advance() increments the event.
        event = sm._event
        if event >= len(PHASES) or sm._step_count + 1 != sm._events_dt[event]:
            return
        self.row["phases"][PHASES[event]] = {
            "bridge": env.scene["green_block"].data.root_link_pose_w[0].tolist(),
            "hand": sm._ee_pos_w(env.scene["robot"])[0].tolist(),
            "yaw": sm._gripper_down_yaw_w[0].item(),
        }

    def finish(self, env):
        self.row["final"] = poses(env)
        self.row["task_success"] = bool(self.term.func(env, **self.term.params)[0].item())
        print("[bridge-probe]", json.dumps(self.row))
        self.active = False
