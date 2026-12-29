"""Compact front-RGB behavior cloning. Requires NumPy and OpenCV. No simulator API."""

from pathlib import Path

import cv2
import numpy as np


def refine(rgb, x, y):
    # Opposite luminance edges resist chroma subsampling near the blue cylinder.
    x0, y0 = round(x), round(y)
    patch = rgb[y0 - 16 : y0 + 17, x0 - 27 : x0 + 28]
    if patch.shape != (33, 55, 3):
        return x, y
    intensity = patch.astype(np.float64) @ np.array([0.299, 0.587, 0.114])

    def mid(a, half, fallback):
        center = len(a) // 2
        k = np.arange(len(a) - 1) - center + 0.5
        g = np.diff(a)
        use = np.abs(np.abs(k) - half) < 3
        w = np.where(use, np.maximum(0, g * np.sign(k)), 0.0)
        p = w[k < 0].sum()
        q = w[k > 0].sum()
        if min(p, q) < 18:
            return fallback
        return 0.5 * ((w[k < 0] @ k[k < 0]) / p + (w[k > 0] @ k[k > 0]) / q)

    dx = mid(np.median(intensity[11:22], axis=0), 18, x - x0)
    dy = mid(np.median(intensity[:, 17:38], axis=1), 9, y - y0)
    return x0 + dx, y0 + dy


def features(rgb, version=3):
    """Soft chromatic component centroids in pixel coordinates. Order B, G, R."""
    if rgb.shape != (480, 640, 3) or rgb.dtype != np.uint8:
        raise ValueError("Expected uint8 RGB at 480x640")
    # Suppress highlights from the lights and the arm by cropping to the lower half.
    z = rgb[216:412, 72:576].astype(np.float32)
    r, g, b = z.transpose(2, 0, 1)
    if version not in (1, 2, 3):
        raise ValueError("Unrecognized feature version")
    blue = (b - g) if version >= 2 else (b - np.maximum(r, g))
    strength = [
        blue / np.maximum(b, 50),
        (g - np.maximum(r, b)) / np.maximum(g, 50),
        np.minimum(np.minimum(r - g, r - b), r - 2 * g + b) / np.maximum(r, 50),
    ]
    results = []
    for channel, c in enumerate(strength):
        lo, hi = [
            (0.075, 0.18) if version >= 2 else (0.085, 0.32),
            (0.12, 0.65),
            (0.085, 0.30),
        ][channel]
        u = np.clip((c - lo) / (hi - lo), 0, 1)
        u[z.max(2) < 55] = 0
        k, labels, stats, _ = cv2.connectedComponentsWithStats(
            (u > 0.15).astype(np.uint8), 8
        )
        if k <= 1 or np.max(stats[1:, 4]) < 55:
            results.append([np.nan, np.nan, 0])
            continue
        pick = 1 + np.argmax(stats[1:, 4])
        x, y, w, h, size = stats[pick]
        mask = labels[y : y + h, x : x + w] == pick
        weights = u[y : y + h, x : x + w] * mask
        m = cv2.moments(weights)
        results.append(
            [x + 72 + m["m10"] / m["m00"], y + 216 + m["m01"] / m["m00"], m["m00"]]
        )
    if version >= 3 and results[0][2] > 0:
        results[0][:2] = refine(rgb, *results[0][:2])
    return np.array(results, dtype=np.float64)


def basis(uv, location, scale):
    a = (uv - location) / scale
    u, v = a.T
    return np.stack([u, v, u * u, v * v, u * v], axis=-1)


class VisualPolicy:
    """Batched 8-D trajectory regressor. The call counter is reset on each rollout reset."""

    def __init__(self, checkpoint_path, *, zero_xy=False):
        with np.load(Path(checkpoint_path), allow_pickle=False) as f:
            self.model = dict(f)
        self.zero_xy = zero_xy
        self.version = int(self.model.get("feature_version", 1))
        self.reset()

    def reset(self):
        self.counter = 0
        self.commands = None
        self.trace = {}
        self.samples = []

    def infer(self, q9, front, wrist):
        n = len(q9)
        if (
            q9.shape != (n, 9)
            or front.shape != (n, 480, 640, 3)
            or front.dtype != np.uint8
        ):
            raise ValueError("Expected batched q[9], RGB [480,640,3]")
        m = self.model
        if self.commands is None:
            self.commands = np.tile(m["mean_action"][:, None, :], (1, n, 1))
        if self.commands.shape[1] != n:
            raise ValueError("Call reset on batch change.")
        t = self.counter
        for j, steps in enumerate(m["steps"]):
            if t not in steps:
                continue
            self.samples.append(
                np.array([features(frame, self.version)[j] for frame in front])
            )
            if t != steps[-1]:
                break
            values = np.stack(self.samples)
            missing = np.all(np.isnan(values), axis=0)
            values[:, missing] = 0.0
            observed = np.nanmedian(values, axis=0)
            observed[missing] = np.nan
            self.samples = []
            uv = observed[:, :2]
            uv = np.where(np.isfinite(uv), uv, m["loc"][j])
            uv = np.clip(uv, m["bounds"][j, 0], m["bounds"][j, 1])
            phi = basis(uv, m["loc"][j], m["scale"][j])
            if self.zero_xy:
                # Matched diagnostic: preserve image extraction, bias and timing.
                phi.fill(0)
            self.trace[j] = observed.tolist()
            start, stop = m["ranges"][j]
            start = max(start, t)
            prediction = m["bias"][start:stop, None, :] + np.einsum(
                "nf,tfa->tna", phi, m["weight"][start:stop]
            )
            if start == t:
                # Suppress command discontinuity when the first image arrives.
                f = np.clip((np.arange(stop - start) + 1) / 12, 0, 1)[:, None, None]
                prediction = self.commands[start:stop] * (1 - f) + prediction * f
            self.commands[start:stop] = prediction
        self.counter += 1
        result = self.commands[min(t, len(self.commands) - 1)].astype(
            np.float32, copy=True
        )
        result[:, 7] = np.where(result[:, 7] > 0, 1.0, -1.0)
        return result
