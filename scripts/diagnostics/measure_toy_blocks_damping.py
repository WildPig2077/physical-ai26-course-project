"""Measure the paired batches collected by toy_blocks_damping.py."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation as Rot


def read(name):
    p = Path(name)
    meta = json.loads((p / "meta.json").read_text())
    # Original recordings used roll_0 for both the first run and its repeat.
    assert meta["mode"] == p.name or (p.name == "first" and meta["mode"] == "roll_0"), p
    if p.name in ("native_0", "aligned_0"):
        assert meta["groups"] == [[4, 100]] * 4, p
    z = dict(np.load(p / "traces.npz"))
    return meta, z


def angles(q):
    return Rot.from_quat(np.roll(q, -1, axis=-1))


def deg(q1, q2):
    return np.degrees((angles(q1) * angles(q2).inv()).magnitude())


def rms(a):
    return np.sqrt(np.mean(a**2))


def norm(a):
    return np.linalg.norm(a, axis=-1)


def first(mask):
    times = np.flatnonzero(mask)
    return int(times[0] + 1) if len(times) else None


def writer(file, rows):
    with open(file, "w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=dict.fromkeys(k for row in rows for k in row))
        w.writeheader()
        for row in rows:
            w.writerow(
                {k: round(float(v), 7) if isinstance(v, (float, np.floating)) else v for k, v in row.items()}
            )


def check(m, a, master, base):
    assert m["cases"] == master["cases"] and m["assets"] == master["assets"]
    assert m["joints"] == master["joints"] and m["origins"] == master["origins"]
    assert m["dt"] == master["dt"] and m["home"] == master["home"]
    startup = master["audit"]["startup"]
    for when, params in m["audit"].items():
        for key, v in params.items():
            if key != "dof_dampings":
                assert np.array_equal(v, startup[key]), (when, key)
            else:
                target = np.repeat(m["groups"], [7, 2], axis=1)
                if when in ["startup", "settled", "before_close"]:
                    target[:] = [4] * 7 + [100] * 2
                if when in ["scalar_write", "after_scene_reset"]:
                    target[:] = 10
                assert np.array_equal(v, target)
    for k in master["cases"]:
        assert np.array_equal(a[k + "_8d"], base[k + "_8d"])
        assert np.array_equal(a[k + "_cmd"], base[k + "_cmd"])
        assert (a[k][1:, :, 25:34] == a[k + "_cmd"][:, None]).all()
        assert np.isfinite(a[k]).all()


def center(m, kind, x):
    p = x[:, 34:37].copy()
    if kind in ["hull", "eight"]:
        p += angles(x[:, 37:41]).apply(np.array(m["basis"]) @ m["offset"])
    return p


# Samples include the initial state, then the result of each action.
# Columns: q[0:9], dq[9:18], hand xyz+wxyz[18:25], targets[25:34],
# object xyz+wxyz[34:41], two contact magnitudes[41:43], object twist[43:49].
def metric(m, k, x):
    x = x.astype(float)
    cmd = x[1:, 25:34]
    q = x[1:, :9]
    v = x[1:, 9:18]
    e = q[:, :7] - cmd[:, :7]
    res = dict(
        initial_q_err=np.max(abs(x[0, :9] - m["home"])),
        initial_dq=np.max(abs(x[0, 9:18])),
        rmse_rad=rms(e),
        peak_error=np.max(abs(e)),
        peak_speed=np.max(abs(v[:, :7])),
    )
    if k.startswith("joint"):
        j = int(k[-1]) - 1
        y = q[15:135, j] - x[0, j]
        out = np.flatnonzero(abs(y - 0.1) > 0.002)
        last = int(out[-1] + 2) if len(out) else 1
        res.update(
            rise90=first(y >= 0.09),
            overshoot_pct=max(0, (y.max() - 0.1) * 1000),
            settle2=last if last <= 120 else None,
            peak_vel=np.abs(v[15:135, j]).max(),
            joint_rms=rms(y - 0.1),
            tail_err=(0.1 - y[-1]),
            coupled_max=np.abs(np.delete(e[15:135], j, axis=1)).max(),
        )
    elif k == "wave":
        # Last two of three cycles. Positive phase delay in msec, sampled after each step.
        period = slice(135, 375)
        res["wave_rms"] = rms(e[period][:, [0, 1, 3, 5]])
        for j in [0, 1, 3, 5]:
            gain = np.fft.rfft(q[period, j])[2] / np.fft.rfft(cmd[period, j])[2]
            res["lag_ms_" + str(j + 1)] = -np.angle(gain) * 1000 / np.pi
            res["gain_" + str(j + 1)] = abs(gain)
    else:
        d = 24 if k.endswith("24") else 60
        # 15 stationary + 42 closing, followed by lift, hold, carry, hold, release.
        lift = 57 + d + 45
        end = lift + d + 60
        assert len(x) == end + 37
        gap = q[:, 7:9].sum(1) * 1000
        res.update(
            close5_steps=first(gap[15:57] <= 5),
            gap_end_mm=gap[56],
            gap_min_mm=gap[15:57].min(),
            peak_close_mm_s=(-v[15:57, 7:].sum(1) * 1000).max(),
            open75_steps=first(gap[end:] >= 75),
            hand_lift_mm=(x[lift, 20] - x[57, 20]) * 1000,
        )
        kind = m["cases"][k]["object"]
        if kind:
            obj = center(m, kind, x)
            both = (x[:, 41:43] > 0.01).all(1)
            rel = angles(x[:, 21:25]).inv().apply(obj - x[:, 18:21])
            delta = norm(rel[57 : end + 1] - rel[57]) * 1000
            rise = (obj[:, 2] - obj[15, 2]) * 1000
            turn = deg(x[15 : end + 1, 37:41], x[15, 37:41])
            success = bool(rise[lift] > 50)
            held = bool(success and np.all(rise[lift : end + 1] > 50) and both[lift : end + 1].all())
            res.update(
                first_both=first(both[16:58]),
                peak_force_N=x[16:58, 41:43].max(),
                mean_force_N=x[46:58, 41:43].mean(),
                lift_mm=rise[lift],
                end_mm=rise[end],
                max_relative_mm=delta.max(),
                relative_end_mm=delta[-1],
                lifted=int(success),
                held=int(held),
                lost=int(success and np.any(rise[lift : end + 1] <= 50)),
                both_fraction=both[lift : end + 1].mean(),
                close_turn_deg=turn[42],
                start_obj_speed=norm(x[0, 43:46]),
                start_obj_omega=norm(x[0, 46:49]),
            )
    return res


def compare(m, k, x, y):
    x = x.astype(float)
    y = y.astype(float)

    def dist(a, b, sl):
        return norm(a[:, sl] - b[:, sl]) * 1000

    q = np.abs(x[:, :7] - y[:, :7]).max(1)
    dq = np.abs(x[:, 9:16] - y[:, 9:16]).max(1)
    hand = dist(x, y, slice(18, 21))
    rot = deg(x[:, 21:25], y[:, 21:25])
    gap = abs((x[:, 7:9] - y[:, 7:9]).sum(1)) * 1000
    row = dict(identical=np.array_equal(x, y), q0=q[0], dq0=dq[0], hand0=hand[0], gap0=gap[0])

    def peak(key, a, threshold):
        row[key] = a.max()
        row[key + "_at"] = int(a.argmax())
        row[key + "_first"] = first(a[1:] > threshold)

    peak("q_rad", q, 0.001)
    peak("dq_rad_s", dq, 0.01)
    peak("hand_mm", hand, 1)
    peak("turn_deg", rot, 0.1)
    peak("gap_mm", gap, 1)
    kind = m["cases"][k]["object"]
    if kind:
        obj = norm(center(m, kind, x) - center(m, kind, y)) * 1000
        theta = deg(x[:, 37:41], y[:, 37:41])
        row.update(
            obj0_mm=obj[0],
            obj0_deg=theta[0],
            obj15_mm=obj[15],
            obj15_deg=theta[15],
            obj15_v=norm(x[15, 43:46] - y[15, 43:46]),
            obj15_w=norm(x[15, 46:49] - y[15, 46:49]),
            obj_close_mm=obj[57],
            obj_close_deg=theta[57],
            obj_end_mm=obj[-37],
        )
        peak("obj_mm", obj[:-36], 1)
        peak("obj_deg", theta[:-36], 1)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="Directory of per-batch results")
    args = parser.parse_args()
    root = args.root
    # Accept either a two-batch alignment check or the complete four-way crossover.
    batches = ["native_0", "aligned_0"]
    if (root / "first").exists():
        batches += ["first", "roll_0", "roll_1", "roll_2", "roll_3", "demo_0"]
    runs = {key: read(root / key) for key in batches}
    m, base = runs["native_0"]
    rows = []
    pairs = []
    pool = {}
    for batch, (cfg, data) in runs.items():
        check(cfg, data, m, base)
        for k in m["cases"]:
            for j, (arm, grip) in enumerate(cfg["groups"]):
                x = data[k][:, j]
                rows.append(dict(batch=batch, case=k, slot=j, arm=arm, grip=grip, **metric(m, k, x)))
                if batch in ["first", "roll_1", "roll_2", "roll_3"]:
                    pool[k, j, arm, grip] = x
    for k in m["cases"]:
        for j in range(4):

            def pair(label, x, y):
                pairs.append(dict(pair=label, case=k, slot=j, **compare(m, k, x, y)))

            pair("aligned", base[k][:, j], runs["aligned_0"][1][k][:, j])
            if "first" not in runs:
                continue
            first_run = runs["first"][1][k][:, j]
            demo = runs["demo_0"][1][k][:, j]
            pair("repeat", first_run, runs["roll_0"][1][k][:, j])
            pair("every_step", first_run, demo)
            pair(["explicit_same", "demo_arm_only", "demo_fingers_only", "mismatch"][j], base[k][:, j], demo)
            for tag, start, end in [
                ("total", (4, 100), (10, 10)),
                ("arm100", (4, 100), (10, 100)),
                ("arm10", (4, 10), (10, 10)),
                ("finger4", (4, 100), (4, 10)),
                ("finger10", (10, 100), (10, 10)),
            ]:
                pair(tag, pool[(k, j) + start], pool[(k, j) + end])
    writer(root / "metrics.csv", rows)
    writer(root / "pairwise.csv", pairs)
    aligned = [r for r in pairs if r["pair"] == "aligned"]
    print("Paired traces equal after alignment:", sum(r["identical"] for r in aligned), "/", len(aligned))
    if (root / "coldbase_0").exists() or (root / "coldoverride_0").exists():
        a, x = read(root / "coldbase_0")
        b, y = read(root / "coldoverride_0")
        check(a, x, a, x)
        check(b, y, a, x)
        k = "eight60"
        assert a["groups"] == [[4, 100]] * 4 and b["groups"] == [[10, 10]] * 4
        assert np.array_equal(x[k][:16], y[k][:16]), "Paired initial states differ before closing"
        cold = []
        for j in range(4):
            left = x[k][:, j]
            right = y[k][:, j]
            cold.append(
                dict(
                    slot=j,
                    base_held=metric(a, k, left)["held"],
                    override_held=metric(b, k, right)["held"],
                    **compare(a, k, left, right),
                )
            )
        writer(root / "cold_pairs.csv", cold)
        print("Peak object separation per slot (mm):", [round(r["obj_mm"], 3) for r in cold])


if __name__ == "__main__":
    main()
