"""Causal axis-angle smoother via quaternion-space EMA with sign alignment."""

import numpy as np


def _aa_to_quat(aa):
    """axis-angle (N,3) -> quaternion (N,4) [w,x,y,z]"""
    aa = np.asarray(aa, dtype=np.float64)
    angle = np.linalg.norm(aa, axis=-1, keepdims=True)  # (N,1)
    safe = angle > 1e-8
    axis = np.where(safe, aa / np.where(safe, angle, 1.0), np.array([0, 0, 1]))
    half = angle * 0.5
    w = np.cos(half)
    xyz = np.sin(half) * axis
    return np.concatenate([w, xyz], axis=-1)  # (N,4)


def _quat_to_aa(q):
    """quaternion (N,4) [w,x,y,z] -> axis-angle (N,3)"""
    q = q / (np.linalg.norm(q, axis=-1, keepdims=True) + 1e-12)
    w = np.clip(q[:, 0:1], -1.0, 1.0)
    angle = 2.0 * np.arccos(np.abs(w))
    sin_half = np.sqrt(np.maximum(1.0 - w ** 2, 0.0))
    safe = sin_half > 1e-8
    axis = np.where(safe, q[:, 1:] / np.where(safe, sin_half, 1.0),
                    np.tile([0, 0, 1], (q.shape[0], 1)))
    # restore sign from w
    sign = np.where(w >= 0, 1.0, -1.0)
    return angle * sign * axis


class BoneSmoother:
    """Causal EMA smoother in quaternion space with sign alignment."""

    def __init__(self, alpha: float = 0.4, n_joints: int = 24):
        self.alpha = alpha
        self.n_joints = n_joints
        self._state = None  # (N,4)

    def smooth(self, bone_axis: list) -> list:
        aa = np.array(bone_axis, dtype=np.float64)   # (24,3)
        q = _aa_to_quat(aa)                           # (24,4)

        if self._state is None:
            self._state = q.copy()
        else:
            # sign alignment: ensure shortest-path interpolation
            dot = np.sum(q * self._state, axis=-1, keepdims=True)
            q = np.where(dot < 0, -q, q)
            blended = self.alpha * q + (1.0 - self.alpha) * self._state
            norm = np.linalg.norm(blended, axis=-1, keepdims=True)
            self._state = blended / (norm + 1e-12)

        return _quat_to_aa(self._state).tolist()
