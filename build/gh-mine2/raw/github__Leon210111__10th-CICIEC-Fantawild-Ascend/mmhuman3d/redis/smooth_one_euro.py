"""One Euro Filter for 24-joint axis-angle data (quaternion space)."""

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


def _alpha(cutoff, dt):
    tau = 1.0 / (2.0 * np.pi * cutoff)
    return 1.0 / (1.0 + tau / dt)


class BoneSmoother:
    """One Euro Filter in quaternion space.

    Args:
        min_cutoff: minimum cutoff frequency (Hz). Lower = smoother at rest.
        beta: speed coefficient. Higher = less lag during fast motion.
        fps: assumed frame rate for dt estimation.
    """

    def __init__(self, min_cutoff: float = 1.0, beta: float = 0.1,
                 fps: float = 30.0, n_joints: int = 24):
        self.min_cutoff = min_cutoff
        self.beta = beta
        self.dt = 1.0 / fps
        self._x = None   # (24,4) filtered signal
        self._dx = None  # (24,4) filtered derivative

    def smooth(self, bone_axis: list) -> list:
        q = _aa_to_quat(np.array(bone_axis, dtype=np.float64))

        if self._x is None:
            self._x = q.copy()
            self._dx = np.zeros_like(q)
            return _quat_to_aa(self._x).tolist()

        # sign alignment
        dot = np.sum(q * self._x, axis=-1, keepdims=True)
        q = np.where(dot < 0, -q, q)

        # derivative estimate
        dx_raw = (q - self._x) / self.dt
        a_d = _alpha(1.0, self.dt)  # fixed 1 Hz cutoff for derivative
        self._dx = a_d * dx_raw + (1.0 - a_d) * self._dx

        # adaptive cutoff
        speed = np.linalg.norm(self._dx, axis=-1, keepdims=True)
        cutoff = self.min_cutoff + self.beta * speed
        a = _alpha(cutoff, self.dt)

        self._x = a * q + (1.0 - a) * self._x
        self._x = self._x / (np.linalg.norm(self._x, axis=-1, keepdims=True) + 1e-12)

        return _quat_to_aa(self._x).tolist()
