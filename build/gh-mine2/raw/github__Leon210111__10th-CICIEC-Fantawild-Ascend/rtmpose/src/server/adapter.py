"""Adapter to make server code work with new engines.

This module provides compatibility between the old server code and new engine structure.
"""

import numpy as np
from src.visualization import draw_skeleton


class VisualizerAdapter:
    """Adapter to replace PoseVisualizer with new draw_skeleton function."""

    def __init__(self, output_dir=None, fps=30.0):
        self.output_dir = output_dir
        self.fps = fps

    def draw_pose(self, frame: np.ndarray, keypoints: np.ndarray, scores: np.ndarray) -> np.ndarray:
        """Draw pose skeleton on frame.

        Args:
            frame: BGR image
            keypoints: Keypoints array (N, K, 2)
            scores: Scores array (N, K)

        Returns:
            Frame with skeleton drawn
        """
        return draw_skeleton(frame, keypoints, scores, kpt_thr=0.4)

    def release(self):
        """Compatibility method."""
        pass
