from __future__ import annotations

import cv2
import numpy as np

from ..base import BaseACLEngine
from .post_processings import multiclass_nms


class YOLOX(BaseACLEngine):

    def __init__(self,
                 onnx_model: str,
                 model_input_size: tuple = (640, 640),
                 mode: str = 'human',
                 nms_thr: float = 0.3,
                 score_thr: float = 0.3,
                 aipp_mode = False,
                 backend: str = 'ascend',
                 device: str = 'npu'):
        super().__init__(onnx_model, device_id=0)
        self.model_input_size = model_input_size
        self.mode = mode
        self.nms_thr = nms_thr
        self.score_thr = score_thr
        self.aipp_mode = aipp_mode
        print(f'load {onnx_model} with {backend} backend')

    def __call__(self, image: np.ndarray):
        inp, ratio = self.preprocess(image)
        outputs = self.infer([inp])
        return self.postprocess(outputs, ratio)

    def preprocess(self, img: np.ndarray):
        """
        differnt from demo, the reason is demo use BaseTool.inference(),
        which perform:(H, W, C) or (Y, U, V)
        build input to (1, 3, H, W)
        img = img.transpose(2, 0, 1)
        img = np.ascontiguousarray(img, dtype=np.float32)
        input = img[None, :, :, :]
        """ 
        if not self.aipp_mode:
            w, h = self.model_input_size
            ratio = min(w / img.shape[1], h / img.shape[0]) 
            padded = np.full((h, w, 3), 114, dtype=np.uint8)
            ratio = min(w / img.shape[1], h / img.shape[0])
            rw, rh = int(img.shape[1] * ratio), int(img.shape[0] * ratio)
            padded[:rh, :rw] = cv2.resize(img, (rw, rh), interpolation=cv2.INTER_LINEAR)
            inp = padded[:, :, ::-1].transpose(2, 0, 1).astype(np.float32)[None]
            return inp, ratio
        else:
            y_plane, u_plane, v_plane = img
            h, w = y_plane.shape
            ratio = min(w / y_plane.shape[1], h / y_plane.shape[0])
            uv = np.empty((height // 2, width), dtype=np.uint8)
            uv[:, 0::2] = u_plane
            uv[:, 1::2] = v_plane
            inp = np.concatenate([y_plane.reshape(-1), uv.reshape(-1)])
            return inp, ratio
            
    # def preprocess(self, img: np.ndarray):
    #     """
    #     differnt from demo, the reason is demo use BaseTool.inference(),which perform:
    #     build input to (1, 3, H, W)
    #     img = img.transpose(2, 0, 1)
    #     img = np.ascontiguousarray(img, dtype=np.float32)
    #     input = img[None, :, :, :]
    #     """ 
    #     w, h = self.model_input_size
    #     padded = np.full((h, w, 3), 114, dtype=np.uint8)
    #     ratio = min(w / img.shape[1], h / img.shape[0])
    #     rw, rh = int(img.shape[1] * ratio), int(img.shape[0] * ratio)
    #     padded[:rh, :rw] = cv2.resize(img, (rw, rh), interpolation=cv2.INTER_LINEAR)
    #     inp = padded[:, :, ::-1].transpose(2, 0, 1).astype(np.float32)[None]
    #     return inp, ratio

    def postprocess(self, outputs, ratio: float) -> np.ndarray:
        boxes = outputs[0][0]    # (N, 5): x1,y1,x2,y2,score
        cls_ids = outputs[1][0]  # (N,): class id, -1 = invalid

        mask = (cls_ids == 0) if self.mode == 'human' else (cls_ids >= 0)
        boxes = boxes[mask]
        if len(boxes) == 0:
            return np.empty((0, 4), dtype=np.float32)

        bboxes = boxes[:, :4] / ratio
        scores = boxes[:, 4]
        dets, keep = multiclass_nms(bboxes, scores[:, None],
                                    nms_thr=self.nms_thr, score_thr=self.score_thr)
        if keep is None or len(keep) == 0:
            return np.empty((0, 4), dtype=np.float32)
        return dets[:, :4].astype(np.float32)

