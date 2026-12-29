"""Bridge between the course observation dictionary and the checked-in RGB policy."""

import numpy as np
import torch

from policy import VisualPolicy


class VisualAdapter:
    def __init__(self, checkpoint, camera_infos, device, *, zero_xy=False):
        if set(camera_infos) != {"front", "wrist"} or any(
            tuple(shape) != (480, 640) for shape in camera_infos.values()
        ):
            raise ValueError(f"Unexpected camera configuration {camera_infos!r}")
        self.student = VisualPolicy(checkpoint, zero_xy=zero_xy)

    def reset(self):
        self.student.reset()

    def get_action(self, observation_dict):
        # Allowlist the three standard observations. No simulator object or GT.
        q = observation_dict["joint_pos"].detach().cpu().numpy().astype(np.float32)
        rgb = [
            observation_dict[key].detach().cpu().numpy().astype(np.uint8)
            for key in ("front", "wrist")
        ]
        if q.ndim != 2 or q.shape[1] != 9 or any(
            frame.shape != (len(q), 480, 640, 3) for frame in rgb
        ):
            raise ValueError("Unexpected joint or camera shape")
        a = np.asarray(self.student.infer(q, *rgb))
        if (
            a.dtype != np.float32
            or a.shape != (len(q), 8)
            or not np.isfinite(a).all()
            or not np.isin(a[:, 7], [-1, 1]).all()
        ):
            raise ValueError("Invalid absolute joint command")
        return torch.from_numpy(a.copy())
