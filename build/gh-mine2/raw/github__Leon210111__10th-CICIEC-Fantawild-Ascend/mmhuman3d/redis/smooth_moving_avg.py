"""Causal quaternion-space moving average smoother for 24-joint axis-angle data."""

import numpy as np
from collections import deque


def _aa_to_quat(aa):
    aa = np.asarray(aa, dtype=np.float64)
    angle = np.linalg.norm(aa, axis=-1, keepdims=True)
    safe = angle > 1e-8
    axis = np.where(safe, aa / np.where(safe, angle, 1.0),
                    np.broadcast_to([0., 0., 1.], aa.shape))
    half = angle * 0.5
    return np.concatenate([np.cos(half), np.sin(half) * axis], axis=-1)


def _quat_to_aa(q):
    q = q / (np.linalg.norm(q, axis=-1, keepdims=True) + 1e-12)
    w = np.clip(q[:, 0:1], -1.0, 1.0)
    angle = 2.0 * np.arccos(np.abs(w))
    sin_half = np.sqrt(np.maximum(1.0 - w ** 2, 0.0))
    safe = sin_half > 1e-8
    axis = np.where(safe, q[:, 1:] / np.where(safe, sin_half, 1.0),
                    np.tile([0., 0., 1.], (q.shape[0], 1)))
    return angle * np.where(w >= 0, 1.0, -1.0) * axis


class BoneSmoother:
    """Causal moving average in quaternion space with sign alignment."""

    def __init__(self, window: int = 5, n_joints: int = 24):
        self.window = window
        self._buf = deque(maxlen=window)  # each entry: (24,4)
        self._last = None

    def smooth(self, bone_axis: list) -> list:
        q = _aa_to_quat(np.array(bone_axis, dtype=np.float64))

        # sign alignment to last accepted frame
        if self._last is not None:
            dot = np.sum(q * self._last, axis=-1, keepdims=True)
            q = np.where(dot < 0, -q, q)
        self._last = q.copy()
        self._buf.append(q)

        mean = np.mean(np.stack(list(self._buf), axis=0), axis=0)  # (24,4)
        mean = mean / (np.linalg.norm(mean, axis=-1, keepdims=True) + 1e-12)
        return _quat_to_aa(mean).tolist()
