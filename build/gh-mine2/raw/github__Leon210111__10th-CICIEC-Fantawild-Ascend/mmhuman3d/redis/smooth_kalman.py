"""Causal quaternion-space Kalman smoother for 24-joint axis-angle data."""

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
    """Per-joint scalar Kalman filter on each quaternion component."""

    def __init__(self, q_noise: float = 1e-3, r_noise: float = 1e-1,
                 n_joints: int = 24):
        self.Q = q_noise   # process noise
        self.R = r_noise   # observation noise
        self.n = n_joints
        self._x = None     # (N,4) state estimate
        self._P = None     # (N,4) error covariance

    def smooth(self, bone_axis: list) -> list:
        z = _aa_to_quat(np.array(bone_axis, dtype=np.float64))  # (24,4)

        if self._x is None:
            self._x = z.copy()
            self._P = np.ones_like(z)
            return _quat_to_aa(self._x).tolist()

        # sign alignment
        dot = np.sum(z * self._x, axis=-1, keepdims=True)
        z = np.where(dot < 0, -z, z)

        # predict
        P_pred = self._P + self.Q

        # update
        K = P_pred / (P_pred + self.R)
        self._x = self._x + K * (z - self._x)
        self._P = (1.0 - K) * P_pred

        # renormalize
        self._x = self._x / (np.linalg.norm(self._x, axis=-1, keepdims=True) + 1e-12)

        return _quat_to_aa(self._x).tolist()
