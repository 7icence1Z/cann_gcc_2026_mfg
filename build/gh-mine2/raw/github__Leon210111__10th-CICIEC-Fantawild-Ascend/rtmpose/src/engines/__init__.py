"""Pose estimation engines for Ascend NPU.

Adapted from rtmlib for Ascend deployment.
"""

from .base import BaseACLEngine
from .object_detection import YOLOX
from .pose_estimation import RTMO, RTMPose
from .solution import Body
from .solution import WholeBody3d
# from .visualization import draw_skeleton, draw_bbox

__all__ = [
    'BaseACLEngine',
    'YOLOX',
    'RTMO',
    'RTMPose',
    'Body',
    'WholeBody3d'
]
