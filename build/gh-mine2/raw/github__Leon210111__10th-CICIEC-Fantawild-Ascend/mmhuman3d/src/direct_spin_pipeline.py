"""Direct SPIN inference without detection stage.

Use cases: controlled environments with centered subjects.
Limitations: degrades with off-center/small subjects, multi-person scenes.
"""

import sys
import json
import numpy as np

sys.path.insert(0, '/usr/local/Ascend/thirdpart/aarch64')
sys.path.insert(0, '/usr/local/Ascend/thirdpart/aarch64/acllite')

from spin_pipeline import SPINEngine, _preprocess


class DirectSpinPipeline:
    """SPIN inference without YOLOX detection."""

    def __init__(self, spin_model: str, device_id: int = 0):
        self.spin = SPINEngine(spin_model, device_id=device_id)
        self.spin.init()

    def __call__(self, img_bgr: np.ndarray, bbox: np.ndarray = None) -> str:
        """Run SPIN on image with optional bbox.

        Args:
            img_bgr: Full frame (H, W, 3)
            bbox: Optional [x1,y1,x2,y2]. If None, uses full frame.

        Returns:
            JSON string with global_orient, body_pose, pred_shape, pred_cam, bbox
        """
        if bbox is None:
            h, w = img_bgr.shape[:2]
            bbox = np.array([0, 0, w, h], dtype=np.float32)

        inp = _preprocess(img_bgr, bbox)
        result = self.spin(inp)
        result['bbox'] = bbox.tolist()
        return json.dumps(result)

    def release(self):
        self.spin.release()
