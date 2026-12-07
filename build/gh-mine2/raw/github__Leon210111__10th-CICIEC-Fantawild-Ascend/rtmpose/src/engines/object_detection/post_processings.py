"""Post-processing utilities for object detection.

Copied and adapted from rtmlib for Ascend NPU deployment.
"""

from typing import Tuple
import numpy as np


def multiclass_nms(bboxes: np.ndarray,
                   scores: np.ndarray,
                   nms_thr: float = 0.45,
                   score_thr: float = 0.1) -> Tuple[np.ndarray, np.ndarray]:
    """Multiclass NMS for object detection.

    Args:
        bboxes (np.ndarray): Bounding boxes in shape (N, 4) [x1, y1, x2, y2]
        scores (np.ndarray): Scores in shape (N, num_classes)
        nms_thr (float): NMS IoU threshold
        score_thr (float): Score threshold

    Returns:
        tuple:
        - dets (np.ndarray): Filtered detections in shape (M, 5) [x1, y1, x2, y2, score]
        - keep (np.ndarray): Indices of kept boxes
    """
    if len(bboxes) == 0:
        return np.empty((0, 5), dtype=np.float32), None

    # Get max score per box
    if scores.ndim == 2:
        max_scores = scores.max(axis=1)
    else:
        max_scores = scores

    # Filter by score threshold
    keep_mask = max_scores > score_thr
    if not keep_mask.any():
        return np.empty((0, 5), dtype=np.float32), None

    bboxes = bboxes[keep_mask]
    max_scores = max_scores[keep_mask]

    # NMS
    x1 = bboxes[:, 0]
    y1 = bboxes[:, 1]
    x2 = bboxes[:, 2]
    y2 = bboxes[:, 3]

    areas = (x2 - x1) * (y2 - y1)
    order = max_scores.argsort()[::-1]

    keep = []
    while order.size > 0:
        i = order[0]
        keep.append(i)

        if order.size == 1:
            break

        xx1 = np.maximum(x1[i], x1[order[1:]])
        yy1 = np.maximum(y1[i], y1[order[1:]])
        xx2 = np.minimum(x2[i], x2[order[1:]])
        yy2 = np.minimum(y2[i], y2[order[1:]])

        w = np.maximum(0.0, xx2 - xx1)
        h = np.maximum(0.0, yy2 - yy1)
        inter = w * h

        iou = inter / (areas[i] + areas[order[1:]] - inter + 1e-6)

        inds = np.where(iou <= nms_thr)[0]
        order = order[inds + 1]

    keep = np.array(keep, dtype=np.int32)
    dets = np.concatenate([bboxes[keep], max_scores[keep, None]], axis=1)

    return dets, keep
