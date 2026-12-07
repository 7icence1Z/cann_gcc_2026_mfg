from __future__ import annotations

import cv2
import numpy as np

from ..base import BaseACLEngine
from .pre_processings import bbox_xyxy2cs, top_down_affine
from .post_processings import get_simcc_maximum, convert_coco_to_openpose


class RTMPose(BaseACLEngine):

    def __init__(self,
                 onnx_model: str,
                 model_input_size: tuple = (192, 256),
                 mean: tuple = (123.675, 116.28, 103.53),
                 std: tuple = (58.395, 57.12, 57.375),
                 to_openpose: bool = False,
                 aipp_mode=False,
                 backend: str = 'ascend',
                 device: str = 'npu'):
        super().__init__(onnx_model, device_id=0)
        self.model_input_size = model_input_size
        self.mean = np.array(mean, dtype=np.float32)
        self.std = np.array(std, dtype=np.float32)
        self.to_openpose = to_openpose
        print(f'load {onnx_model} with {backend} backend')

    def __call__(self, image: np.ndarray, bboxes: list = []):
        if len(bboxes) == 0:
            bboxes = [[0, 0, image.shape[1], image.shape[0]]]

        keypoints, scores = [], []
        for bbox in bboxes:
            img, center, scale = self.preprocess(image, bbox)
            outputs = self.infer([img])
            kpts, score = self.postprocess(outputs, center, scale)
            keypoints.append(kpts)
            scores.append(score)

        keypoints = np.concatenate(keypoints, axis=0)
        scores = np.concatenate(scores, axis=0)

        if self.to_openpose:
            keypoints, scores = convert_coco_to_openpose(keypoints, scores)

        return keypoints, scores

    def preprocess(self, img: np.ndarray, bbox: list, aipp_mode="False"):
        # if aipp_mode:
        #     bbox = np.array(bbox)
        #     center, scale = bbox_xyxy2cs(bbox, padding=1.25)
        #     resized_img, scale = top_down_affine(self.model_input_size, scale, center, img)
        bbox = np.array(bbox)
        center, scale = bbox_xyxy2cs(bbox, padding=1.25)
        resized_img, scale = top_down_affine(self.model_input_size, scale, center, img)

        inp = (resized_img.astype(np.float32) - self.mean) / self.std
        inp = inp.transpose(2, 0, 1)[None]  # HWC->NCHW
        return np.ascontiguousarray(inp, dtype=np.float32), center, scale

    def call_nv12(self, nv12: np.ndarray, shape: tuple, bboxes: list = []):
        """AIPP path: affine warp NV12 per bbox, feed to AIPP model (no CPU normalize)."""
        src_h, src_w = shape
        if len(bboxes) == 0:
            bboxes = [[0, 0, src_w, src_h]]
        dst_w, dst_h = self.model_input_size
        # reconstruct full BGR for affine warp (needed for correct warpAffine)
        nv12_full = nv12.reshape(src_h * 3 // 2, src_w)
        bgr = cv2.cvtColor(nv12_full, cv2.COLOR_YUV2BGR_NV12)
        keypoints, scores = [], []
        for bbox in bboxes:
            center, scale = bbox_xyxy2cs(np.array(bbox), padding=1.25)
            warped, scale = top_down_affine(self.model_input_size, scale, center, bgr)
            # convert warped BGR patch back to NV12 for AIPP
            yuv = cv2.cvtColor(warped, cv2.COLOR_BGR2YUV_I420)
            # YUV_I420 layout: Y(dst_h, dst_w), U(dst_h//2, dst_w//2), V(dst_h//2, dst_w//2)
            # cv2 stores as (dst_h*3//2, dst_w): Y rows, then U rows packed at dst_w stride
            # U plane: dst_h//2 rows × dst_w//2 cols, stored as dst_h//4 rows × dst_w cols
            u = yuv[dst_h:dst_h + dst_h//4].reshape(dst_h//2, dst_w//2)
            v = yuv[dst_h + dst_h//4:].reshape(dst_h//2, dst_w//2)
            uv = np.empty((dst_h//2, dst_w), dtype=np.uint8)
            uv[:, 0::2] = u; uv[:, 1::2] = v
            tensor = np.concatenate([yuv[:dst_h].reshape(-1), uv.reshape(-1)])
            outputs = self.infer([tensor])
            kpts, score = self.postprocess(outputs, center, scale)
            keypoints.append(kpts)
            scores.append(score)
        keypoints = np.concatenate(keypoints, axis=0)
        scores = np.concatenate(scores, axis=0)
        if self.to_openpose:
            keypoints, scores = convert_coco_to_openpose(keypoints, scores)
        return keypoints, scores
    
    # def preprocess(self, img: np.ndarray, bbox: list):
    #     """Do preprocessing for RTMPose model inference.

    #     Args:
    #         img (np.ndarray): Input image in shape.
    #         bbox (list):  xyxy-format bounding box of target.

    #     Returns:
    #         tuple:
    #         - resized_img (np.ndarray): Preprocessed image.
    #         - center (np.ndarray): Center of image.
    #         - scale (np.ndarray): Scale of image.
    #     """
    #     bbox = np.array(bbox)

    #     # get center and scale
    #     center, scale = bbox_xyxy2cs(bbox, padding=1.25)

    #     # do affine transformation
    #     resized_img, scale = top_down_affine(self.model_input_size, scale,
    #                                          center, img)
    #     # normalize image
    #     if self.mean is not None:
    #         self.mean = np.array(self.mean)
    #         self.std = np.array(self.std)
    #         resized_img = (resized_img - self.mean) / self.std
    #     return resized_img, center, scale


    def postprocess(self, outputs, center, scale, simcc_split_ratio: float = 2.0):
        simcc_x, simcc_y = outputs[0], outputs[1]
        if simcc_x.ndim == 2:
            simcc_x = simcc_x[None]
            simcc_y = simcc_y[None]

        locs, scores = get_simcc_maximum(simcc_x, simcc_y)
        keypoints = locs / simcc_split_ratio
        keypoints = keypoints / np.array(self.model_input_size) * np.array(scale)
        keypoints = keypoints + np.array(center) - 0.5 * np.array(scale)

        return keypoints, scores
