from __future__ import annotations

import cv2
import numpy as np

from .rtmpose import RTMPose
from .pre_processings import bbox_xyxy2cs
from .post_processings import convert_coco_to_openpose


class RTMPoseAipp(RTMPose):
    """RTMPose variant that accepts raw YUV420p planes and builds NV12 for AIPP."""

    def call_yuv420p(self, y: np.ndarray, u: np.ndarray, v: np.ndarray,
                     shape: tuple, bboxes: list = []) -> tuple:
        src_h, src_w = shape
        if len(bboxes) == 0:
            bboxes = [[0, 0, src_w, src_h]]

        dst_w, dst_h = self.model_input_size  # (192, 256)
        keypoints, scores = [], []

        for bbox in bboxes:
            center, scale = bbox_xyxy2cs(np.array(bbox), padding=1.25)
            x1 = int(np.clip(center[0] - scale[0] / 2, 0, src_w)) & ~1
            y1 = int(np.clip(center[1] - scale[1] / 2, 0, src_h)) & ~1
            x2 = (int(np.clip(center[0] + scale[0] / 2, 0, src_w)) + 1) & ~1
            y2 = (int(np.clip(center[1] + scale[1] / 2, 0, src_h)) + 1) & ~1
            cw, ch = max(x2 - x1, 2), max(y2 - y1, 2)

            y_crop = cv2.resize(y[y1:y2, x1:x2], (dst_w, dst_h), interpolation=cv2.INTER_LINEAR)
            ux1, uy1 = x1 // 2, y1 // 2
            u_crop = cv2.resize(u[uy1:uy1 + ch // 2, ux1:ux1 + cw // 2], (dst_w // 2, dst_h // 2), interpolation=cv2.INTER_LINEAR)
            v_crop = cv2.resize(v[uy1:uy1 + ch // 2, ux1:ux1 + cw // 2], (dst_w // 2, dst_h // 2), interpolation=cv2.INTER_LINEAR)

            uv = np.empty((dst_h // 2, dst_w), dtype=np.uint8)
            uv[:, 0::2] = u_crop
            uv[:, 1::2] = v_crop
            tensor = np.concatenate([y_crop.reshape(-1), uv.reshape(-1)])

            outputs = self.infer([tensor])
            kpts, score = self.postprocess(outputs, center, scale)
            keypoints.append(kpts)
            scores.append(score)

        keypoints = np.concatenate(keypoints, axis=0)
        scores = np.concatenate(scores, axis=0)
        if self.to_openpose:
            keypoints, scores = convert_coco_to_openpose(keypoints, scores)
        return keypoints, scores
