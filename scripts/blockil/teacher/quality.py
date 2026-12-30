"""Separate demonstration screening after physics replay, not the public score."""

import numpy as np
from scipy.spatial.transform import Rotation


def score(path):
    with np.load(path) as f:
        obj = f["obj"]
        pf = f["pf"]
        net = f["net"]
        f["bf"]
        init = f["initial"]
        settle = f["settled"]
    T, n = obj.shape[:2]
    if T != 1615:
        raise ValueError("Check only complete recordings")
    delta = obj[:, :, :3, :3] - obj[:, :, 3:4, :3]
    rot = Rotation.from_quat(np.roll(obj[:, :, 3, 3:].reshape(-1, 4), -1, axis=1)).inv()
    d = np.einsum("tnij,tnkj->tnki", rot.as_matrix().reshape(T, n, 3, 3), delta)
    inside = ((d > [-0.1425, -0.0959, 0]) & (d < [0.1332, 0.0932, 0.11])).all(-1)
    success = inside.all(-1)
    mag = lambda x: np.linalg.norm(x, axis=-1)
    rest = mag(net - pf.sum(3)).max(2)
    box = mag(pf[:, :, :, 3, :]).max(2)
    arms = mag(pf[:, :, :9, :, :]).max((2, 3))
    grip = (mag(pf[:, :, 9:11, :3, :]) > 0.1).all(2)
    lifted = grip & (obj[:, :, :3, 2] - obj[160:190, :, :3, 2].mean(axis=0) > 0.03)
    stable = mag(obj[-30:, :, :3, :3] - obj[-1, :, :3, :3]).max((0, 2))
    start = (rest[:1] > 0.1).sum(0)
    stray = (rest[1:] > 0.1).sum(0)
    collision = (box > 0.1).sum(0)
    held = np.stack([lifted[t : t + 5].all(0) for t in range(T - 4)]).any(0)
    released = mag(pf[-30:, :, 9:11, :3, :]).max((0, 2, 3)) < 0.1
    rows = []
    for i in range(n):
        lift = "".join("GBR"[k] for k in range(3) if held[i, k])
        last = "".join("GBR"[k] for k in range(3) if inside[-30:, i, k].all())
        qualified = (
            lift == last == "GBR"
            and stray[i] == 0
            and collision[i] == 0
            and stable[i] < 0.002
            and arms[:, i].max() < 0.1
            and released[i]
        )
        rows.append(
            dict(
                batch=path.stem,
                lane=i,
                passed=int(qualified),
                success=int(success[:, i].any()),
                step=(int(success[:, i].argmax()) + 1 if success[:, i].any() else -1),
                lift=lift,
                stable=last,
                start=start[i],
                stray=stray[i],
                box=collision[i],
                arm=(arms[:, i] > 0.1).sum(),
                release=int(released[i]),
                disp_mm=round(1000 * stable[i], 3),
                **{
                    f"{'GBR'[k]}_{'xy'[a]}": round(float(init[i, k, a]), 5)
                    for k in range(3)
                    for a in range(2)
                },
            )
        )
    print(
        path,
        len(rows),
        "success",
        int(success.any(0).sum()),
        "quality",
        sum(r["passed"] for r in rows),
        "stable",
        inside[-30:].all(0).sum(0),
        "lifted",
        held.sum(0),
        "box",
        (collision > 0).sum(),
        "untracked",
        (stray > 0).sum(),
        "start",
        (start > 0).sum(),
        "settling",
        np.median(obj[160, :, :3, :3] - settle[:, :3, :3], axis=0).round(5),
    )
    return rows
