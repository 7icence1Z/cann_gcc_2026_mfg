"""Causal SLERP-based smoother for 24-joint axis-angle data."""

import numpy as np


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


def _slerp(q0, q1, t):
    """Vectorized SLERP: q0,q1 (N,4), t scalar -> (N,4)"""
    dot = np.sum(q0 * q1, axis=-1, keepdims=True)
    q1 = np.where(dot < 0, -q1, q1)
    dot = np.abs(dot)
    # fall back to lerp when angle is tiny
    theta = np.arccos(np.clip(dot, 0.0, 1.0))
    sin_theta = np.sin(theta)
    safe = sin_theta > 1e-8
    w0 = np.where(safe, np.sin((1.0 - t) * theta) / np.where(safe, sin_theta, 1.0), 1.0 - t)
    w1 = np.where(safe, np.sin(t * theta) / np.where(safe, sin_theta, 1.0), t)
    return w0 * q0 + w1 * q1


class BoneSmoother:
    """Causal SLERP smoother: interpolates toward current frame each step.

    Args:
        alpha: interpolation weight toward current frame (0=frozen, 1=no smooth).
    """

    def __init__(self, alpha: float = 0.4, n_joints: int = 24):
        self.alpha = alpha
        self._state = None  # (24,4)

    def smooth(self, bone_axis: list) -> list:
        q = _aa_to_quat(np.array(bone_axis, dtype=np.float64))

        if self._state is None:
            self._state = q.copy()
        else:
            self._state = _slerp(self._state, q, self.alpha)

        return _quat_to_aa(self._state).tolist()
