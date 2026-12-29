"""Fit compact RGB-only imitation regressors. Input features are derived solely from front RGB."""

import numpy as np

from policy import basis
from reader import STEPS


def model_fit(x, y, reg):
    # The quadratic terms are centered and penalized separately from the first-order terms.
    mu = x.mean(0)
    scale = x.std(0).clip(1.0)
    X = basis(x, mu, scale)
    Z = X - X.mean(0)
    mat = np.linalg.solve(Z.T @ Z + np.diag([0.002, 0.002, reg, reg, reg]), Z.T)
    W = (mat @ y.reshape(len(y), -1)).reshape(5, *y.shape[1:])
    bias = y.mean(0) - np.einsum("f,fta->ta", X.mean(0), W)
    return mu, scale, W, bias


def predict(model, x):
    mu, scale, W, bias = model
    return bias + np.einsum("nf,fta->nta", basis(x, mu, scale), W)


def err_degree(a, b):
    return np.rad2deg(np.abs(a[:, :, :7] - b[:, :, :7])).mean((1, 2))


def run(data, actions, tag):
    # All demonstrations must have the same gripper timing before pooling commands by frame.
    y = actions.astype(np.float64)
    assert np.all(y[:, :, 7] == y[0, :, 7]) and np.all(np.abs(y[:, :, 7]) == 1.0)
    events = np.where(np.diff(y[0, :, 7]))[0] + 1
    assert len(events) == 6 and y[0, 0, 7] == y[0, -1, 7] == 1
    starts = events[::2]
    ends = events[1::2]
    boundaries = np.r_[0, ends[:-1] + 42, len(y[0])]
    ranges = np.stack([boundaries[:-1], boundaries[1:]], axis=1)
    assert np.all(STEPS[:, -1] < starts - 100)
    n = len(y)
    z = np.nanmedian(data, axis=2)
    assert n >= 5 and np.isfinite(z).all()
    saved = dict(
        feature_version=np.array(3),
        mean_action=y.mean(0).astype("f"),
        steps=STEPS,
        ranges=ranges,
        loc=np.empty((3, 2)),
        scale=np.empty((3, 2)),
        bounds=np.empty((3, 2, 2)),
        bias=np.empty_like(y[0]),
        weight=np.zeros((y.shape[1], 5, 8)),
    )
    folds = {}
    cv = np.empty_like(y)
    for j, (start, stop) in enumerate(ranges):
        x = z[:, j, :2]
        target = y[:, start:stop]
        a = starts[j] - start
        region = slice(a - 6, a + 10)
        scores = {}
        predictions = {}
        for reg in [1.0e6, 8.0, 1.0, 0.1, 0.01]:
            yh = np.empty_like(target)
            for i in range(n):
                mask = np.arange(n) != i
                model = model_fit(x[mask], target[mask], reg)
                s = model[1]
                clip_x = np.clip(
                    x[i : i + 1], x[mask].min(0) - 1.25 * s, x[mask].max(0) + 1.25 * s
                )
                yh[i] = predict(model, clip_x)[0]
            mae = err_degree(yh[:, region], target[:, region])
            scores[reg] = dict(
                mean=float(mae.mean()), max=float(mae.max()), fold=mae.tolist()
            )
            predictions[reg] = yh
        reg = min(scores, key=lambda z: scores[z]["mean"] + 0.15 * scores[z]["max"])
        folds["BGR"[j]] = dict(selected=reg, leave_one_out_deg=scores)
        print(
            "BGR"[j],
            "at close, LOOCV MAE deg",
            [(k, round(v["mean"], 4)) for k, v in scores.items()],
            flush=True,
        )
        cv[:, start:stop] = predictions[reg]
        model = model_fit(x, target, reg)
        mu, scale, W, bias = model
        saved["loc"][j] = mu
        saved["scale"][j] = scale
        saved["bounds"][j] = np.stack(
            [x.min(0) - 1.25 * scale, x.max(0) + 1.25 * scale]
        )
        saved["bias"][start:stop] = bias
        saved["weight"][start:stop] = W.transpose(1, 0, 2)
    # Simulate the exact deployment schedule for cross-validated commands.
    for j, (_, last) in enumerate(ranges):
        t = STEPS[j, -1]
        if t >= ranges[j, 0]:
            k = ranges[j, 0]
            gain = np.clip((np.arange(k, last) - t + 1) / 12, 0.0, 1.0)[None, :, None]
            # Before the first image, only a training-fold mean is available.
            avg = (y[:, k:last].sum(0)[None] - y[:, k:last]) / (n - 1)
            cv[:, k:last] = cv[:, k:last] * gain + avg * (1 - gain)
    base = (y.sum(0)[None] - y) / (n - 1)
    report = dict(
        n=n,
        arms_mae_deg=err_degree(cv, y).tolist(),
        mean_path_mae_deg=err_degree(base, y).tolist(),
        folds=folds,
        centers_px=z[:, :, :2].tolist(),
        component_area=z[:, :, 2].tolist(),
    )
    np.savez_compressed(tag.with_suffix(".npz"), **saved)
    print(
        "Mean deltas, predicted vs mean path",
        np.mean(report["arms_mae_deg"]),
        np.mean(report["mean_path_mae_deg"]),
    )
    return report
