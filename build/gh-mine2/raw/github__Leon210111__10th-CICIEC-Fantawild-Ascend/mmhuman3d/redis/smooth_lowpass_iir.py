"""Causal first-order IIR low-pass filter for 24-joint axis-angle data (quaternion space)."""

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


class BoneSmoother:
    """First-order IIR low-pass filter in quaternion space.

    Args:
        cutoff_hz: cutoff frequency in Hz.
        fps: assumed frame rate.
    """

    def __init__(self, cutoff_hz: float = 5.0, fps: float = 30.0,
                 n_joints: int = 24):
        dt = 1.0 / fps
        tau = 1.0 / (2.0 * np.pi * cutoff_hz)
        self.alpha = 1.0 / (1.0 + tau / dt)  # same as EMA but physically parameterized
        self._state = None

    def smooth(self, bone_axis: list) -> list:
        q = _aa_to_quat(np.array(bone_axis, dtype=np.float64))

        if self._state is None:
            self._state = q.copy()
            return _quat_to_aa(self._state).tolist()

        dot = np.sum(q * self._state, axis=-1, keepdims=True)
        q = np.where(dot < 0, -q, q)

        blended = self.alpha * q + (1.0 - self.alpha) * self._state
        self._state = blended / (np.linalg.norm(blended, axis=-1, keepdims=True) + 1e-12)

        return _quat_to_aa(self._state).tolist()
