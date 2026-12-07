from __future__ import annotations

import cv2
import numpy as np

from ..base import BaseACLEngine
from ..object_detection.post_processings import multiclass_nms
from .post_processings import convert_coco_to_openpose


class RTMO(BaseACLEngine):

    def __init__(self,
                 onnx_model: str,
                 model_input_size: tuple = (640, 640),
                 mean: tuple = None,
                 std: tuple = None,
                 nms_thr: float = 0.45,
                 score_thr: float = 0.3,
                 to_openpose: bool = False,
                 backend: str = 'ascend',
                 device: str = 'npu'):
        super().__init__(onnx_model, device_id=0)
        self.model_input_size = model_input_size
        self.mean = np.array(mean) if mean is not None else None
        self.std = np.array(std) if std is not None else None
        self.nms_thr = nms_thr
        self.score_thr = score_thr
        self.to_openpose = to_openpose
        print(f'load {onnx_model} with {backend} backend')

    def __call__(self, image: np.ndarray, nms_thr: float = None, score_thr: float = None):
        nms_thr = nms_thr or self.nms_thr
        score_thr = score_thr or self.score_thr

        inp, ratio = self.preprocess(image)
        outputs = self.infer([inp])
        keypoints, scores = self.postprocess(outputs, ratio, nms_thr, score_thr)

        if self.to_openpose:
            keypoints, scores = convert_coco_to_openpose(keypoints, scores)

        return keypoints, scores

    def preprocess(self, img: np.ndarray):
        h, w = self.model_input_size
        padded = np.full((h, w, 3), 114, dtype=np.uint8)
        ratio = min(h / img.shape[0], w / img.shape[1])
        rh, rw = int(img.shape[0] * ratio), int(img.shape[1] * ratio)
        padded[:rh, :rw] = cv2.resize(img, (rw, rh), interpolation=cv2.INTER_LINEAR)

        if self.mean is not None:
            padded = (padded.astype(np.float32) - self.mean) / self.std

        inp = padded[:, :, ::-1].transpose(2, 0, 1).astype(np.float32)[None]
        return np.ascontiguousarray(inp), ratio

    def postprocess(self, outputs, ratio: float, nms_thr: float, score_thr: float):
        det_outputs, pose_outputs = outputs[0], outputs[1]
        final_boxes = det_outputs[0, :, :4] / ratio
        final_scores = det_outputs[0, :, 4]
        keypoints = pose_outputs[0, :, :, :2] / ratio
        kpt_scores = pose_outputs[0, :, :, 2]

        dets, keep = multiclass_nms(final_boxes, final_scores[:, None],
                                    nms_thr=nms_thr, score_thr=score_thr)
        if keep is not None and len(keep) > 0:
            keypoints = keypoints[keep]
            kpt_scores = kpt_scores[keep]
        else:
            keypoints = np.zeros((0, keypoints.shape[1], 2), dtype=np.float32)
            kpt_scores = np.zeros((0, kpt_scores.shape[1]), dtype=np.float32)

        return keypoints, kpt_scores
