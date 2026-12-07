from __future__ import annotations

import cv2
import numpy as np

from .yolox import YOLOX


class YOLOXAipp(YOLOX):
    """YOLOX variant that accepts raw YUV420p planes and builds NV12 for AIPP."""

    def call_yuv420p(self, y: np.ndarray, u: np.ndarray, v: np.ndarray, shape: tuple) -> np.ndarray:
        src_h, src_w = shape
        dst_w, dst_h = self.model_input_size
        scale = min(dst_w / src_w, dst_h / src_h)
        rw = max(2, int(round(src_w * scale)) & ~1)
        rh = max(2, int(round(src_h * scale)) & ~1)
        pad_left = ((dst_w - rw) // 2) & ~1
        pad_top = ((dst_h - rh) // 2) & ~1

        y_canvas = np.full((dst_h, dst_w), 16, dtype=np.uint8)
        u_canvas = np.full((dst_h // 2, dst_w // 2), 128, dtype=np.uint8)
        v_canvas = np.full((dst_h // 2, dst_w // 2), 128, dtype=np.uint8)

        y_canvas[pad_top:pad_top + rh, pad_left:pad_left + rw] = cv2.resize(y, (rw, rh), interpolation=cv2.INTER_LINEAR)
        u_canvas[pad_top // 2:pad_top // 2 + rh // 2, pad_left // 2:pad_left // 2 + rw // 2] = cv2.resize(u, (rw // 2, rh // 2), interpolation=cv2.INTER_LINEAR)
        v_canvas[pad_top // 2:pad_top // 2 + rh // 2, pad_left // 2:pad_left // 2 + rw // 2] = cv2.resize(v, (rw // 2, rh // 2), interpolation=cv2.INTER_LINEAR)

        uv = np.empty((dst_h // 2, dst_w), dtype=np.uint8)
        uv[:, 0::2] = u_canvas
        uv[:, 1::2] = v_canvas
        tensor = np.concatenate([y_canvas.reshape(-1), uv.reshape(-1)])

        outputs = self.infer([tensor])
        dets = self.postprocess(outputs, scale)
        if len(dets):
            dets[:, [0, 2]] -= pad_left / scale
            dets[:, [1, 3]] -= pad_top / scale
        return dets

    def call_nv12(self, nv12: np.ndarray, shape: tuple) -> np.ndarray:
        """NV12 fast path: letterbox-resize NV12 to model input size."""
        src_h, src_w = shape
        dst_w, dst_h = self.model_input_size
        scale = min(dst_w / src_w, dst_h / src_h)
        rw = max(2, int(src_w * scale) & ~1)
        rh = max(2, int(src_h * scale) & ~1)
        pad_left = ((dst_w - rw) // 2) & ~1
        pad_top = ((dst_h - rh) // 2) & ~1
        y = nv12[:src_h * src_w].reshape(src_h, src_w)
        uv = nv12[src_h * src_w:].reshape(src_h // 2, src_w)
        u = uv[:, 0::2]; v = uv[:, 1::2]
        y_canvas = np.full((dst_h, dst_w), 16, dtype=np.uint8)
        uv_canvas = np.full((dst_h // 2, dst_w), 128, dtype=np.uint8)
        y_canvas[pad_top:pad_top + rh, pad_left:pad_left + rw] = cv2.resize(y, (rw, rh))
        u_r = cv2.resize(u, (rw // 2, rh // 2))
        v_r = cv2.resize(v, (rw // 2, rh // 2))
        uv_canvas[pad_top // 2:pad_top // 2 + rh // 2, pad_left:pad_left + rw:2] = u_r
        uv_canvas[pad_top // 2:pad_top // 2 + rh // 2, pad_left + 1:pad_left + rw:2] = v_r
        tensor = np.concatenate([y_canvas.reshape(-1), uv_canvas.reshape(-1)])
        outputs = self.infer([tensor])
        dets = self.postprocess(outputs, scale)
        if len(dets):
            dets[:, [0, 2]] -= pad_left / scale
            dets[:, [1, 3]] -= pad_top / scale
        return dets

def yuv420p_to_nv12(y_plane: np.ndarray, u_plane: np.ndarray, v_plane: np.ndarray) -> np.ndarray:
    height, width = y_plane.shape
    uv = np.empty((height // 2, width), dtype=np.uint8)
    uv[:, 0::2] = u_plane
    uv[:, 1::2] = v_plane
    return np.concatenate([y_plane.reshape(-1), uv.reshape(-1)])