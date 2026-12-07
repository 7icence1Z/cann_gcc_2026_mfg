"""SPIN inference pipeline for Ascend NPU.

Two-stage: YOLOX (person detection) -> SPIN (SMPL param regression)
Output: JSON with global_orient, body_pose, pred_shape, pred_cam
"""

import sys
import json
import cv2
import numpy as np

sys.path.insert(0, '/usr/local/Ascend/thirdpart/aarch64')
sys.path.insert(0, '/usr/local/Ascend/thirdpart/aarch64/acllite')
sys.path.insert(0, '/home/HwHiAiUser/nvme/ai_development/rtmpose/src')

from engines.base import BaseACLEngine
from engines.object_detection.yolox import YOLOX

_MEAN = np.array([123.675, 116.28,  103.53],  dtype=np.float32)
_STD  = np.array([58.395,  57.12,   57.375],  dtype=np.float32)


def _preprocess(img_bgr: np.ndarray, bbox: np.ndarray) -> np.ndarray:
    """Crop square bbox region, resize to 224x224, normalize. Returns (1,3,224,224)."""
    x1, y1, x2, y2 = bbox.astype(int)
    sq = max(x2 - x1, y2 - y1)
    # square crop from (x1, y1) with side=sq, clamped to image bounds
    cx1, cy1 = max(x1, 0), max(y1, 0)
    cx2, cy2 = min(x1 + sq, img_bgr.shape[1]), min(y1 + sq, img_bgr.shape[0])

    crop = img_bgr[cy1:cy2, cx1:cx2]
    crop = cv2.resize(crop, (224, 224), interpolation=cv2.INTER_LINEAR)
    crop = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB).astype(np.float32)
    crop = (crop - _MEAN) / _STD
    return crop.transpose(2, 0, 1)[None]  # (1,3,224,224)


class SPINEngine(BaseACLEngine):
    def __init__(self, model_path: str, device_id: int = 0):
        super().__init__(model_path, device_id)

    def __call__(self, img_tensor: np.ndarray) -> dict:
        outputs = self.infer([img_tensor])
        global_orient, body_pose, pred_shape, pred_cam = outputs
        return {
            'global_orient': global_orient[0].tolist(),   # (1,3)
            'body_pose':     body_pose[0].tolist(),        # (23,3)
            'pred_shape':    pred_shape[0].tolist(),       # (10,)
            'pred_cam':      pred_cam[0].tolist(),         # (3,)
        }


class SpinPipeline:
    def __init__(self,
                 det_model: str,
                 spin_model: str,
                 det_input_size: tuple = (416, 416),
                 device_id: int = 0):
        self.detector = YOLOX(det_model, model_input_size=det_input_size)
        self.detector.init()
        self.spin = SPINEngine(spin_model, device_id=device_id)
        self.spin.init()

    def __call__(self, img_bgr: np.ndarray) -> str:
        """Run full pipeline. Returns JSON string."""
        bboxes = self.detector(img_bgr)  # (N,4) x1y1x2y2
        if len(bboxes) == 0:
            return json.dumps({'error': 'no person detected'})

        bbox = bboxes[0]  # use highest-score detection
        inp = _preprocess(img_bgr, bbox)
        result = self.spin(inp)
        result['bbox'] = bbox.tolist()
        return json.dumps(result)

    def release(self):
        self.detector.release()
        self.spin.release()
