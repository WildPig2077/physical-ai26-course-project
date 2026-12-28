"""Post-step PhysX contact evidence for a single Toy Blocks environment."""

import json
import math

import torch

from simulator.utils.rollout_log import toy_blocks_reset_scenes


def nonzero_contact_pairs(forces, links, filters):
    """Return measured force vectors with their matching links and targets."""
    hits = []
    for link, targets in zip(links, forces, strict=True):
        for target, force in zip(filters, targets, strict=True):
            if not all(math.isfinite(value) for value in force):
                raise ValueError(f"Non-finite contact force for {link} and {target}")
            if any(force):
                hits.append({"link": link, "target": target, "force_N": force})
    return hits


class ToyBlocksContactLog:
    """Record filtered arm contacts without changing teacher commands."""

    def __init__(self, env, path, run_id):
        import omni.usd
        from pxr import Usd, UsdPhysics

        if env.num_envs != 1 or not math.isclose(env.step_dt, env.physics_dt):
            raise ValueError("Contact diagnostics require one environment and one physical step per command")
        stage = omni.usd.get_context().get_stage()
        walls = sorted(
            str(prim.GetPath())
            for prim in Usd.PrimRange.Stage(stage, Usd.TraverseInstanceProxies())
            if "/World/envs/env_0/Scene/" in str(prim.GetPath())
            and "/Assembly523/" in str(prim.GetPath())
            and any(part in str(prim.GetPath()) for part in ("/New46/", "/New47/", "/New_048/"))
            and prim.HasAPI(UsdPhysics.CollisionAPI)
            and prim.GetAttribute("physics:collisionEnabled").Get()
        )
        if len(walls) != 3:
            raise RuntimeError(f"Expected the three T018 rear-wall colliders, found {walls}")
        robot = env.scene["robot"]
        targets = {
            "rear_wall": walls,
            "storage_box": list(env.scene["storage_box"].root_physx_view.prim_paths),
        }
        targets.update(
            (name, list(env.scene[name].root_physx_view.prim_paths)) for name in env.cfg.tracked_object_names
        )
        if any(len(paths) != 1 for name, paths in targets.items() if name != "rear_wall"):
            raise RuntimeError(f"Expected one rigid actor per object, found {targets}")
        self.filters = [(kind, prim) for kind, paths in targets.items() for prim in paths]
        patterns = [prim for _, prim in self.filters]
        self.links = list(robot.body_names)
        self.views = [
            env.sim.physics_sim_view.create_rigid_contact_view(
                f"/World/envs/env_0/Robot/{link}", filter_patterns=patterns
            )
            for link in self.links
        ]
        if any(view.sensor_count != 1 or view.filter_count != len(patterns) for view in self.views):
            raise RuntimeError("Incomplete arm contact views")
        self.dt = env.physics_dt
        self.run_id = run_id
        self.round_id = -1
        path.parent.mkdir(parents=True, exist_ok=True)
        self.stream = path.open("x", encoding="utf-8")

    def _write(self, row):
        self.stream.write(json.dumps(row, allow_nan=False) + "\n")

    def start_round(self, env):
        self.round_id += 1
        self._write({
            "run_id": self.run_id,
            "round_id": self.round_id,
            "env_id": 0,
            "step": 0,
            "physics_dt_s": self.dt,
            "reset": toy_blocks_reset_scenes(env)[0],
            "filters": self.filters,
        })
        self.stream.flush()

    def sample(self, step, stage, action):
        forces = torch.stack([
            view.get_contact_force_matrix(dt=self.dt).reshape(len(self.filters), 3) for view in self.views
        ]).tolist()
        self._write({
            "run_id": self.run_id,
            "round_id": self.round_id,
            "env_id": 0,
            "step": step,
            "stage": stage,
            "action": action[0].tolist(),
            "contacts": nonzero_contact_pairs(forces, self.links, self.filters),
        })

    def finish_round(self):
        self.stream.flush()

    def close(self):
        self.stream.close()
