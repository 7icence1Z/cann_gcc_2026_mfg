"""RetinaFace-based face detector."""

from __future__ import annotations

import math
from typing import Any

import cv2
import numpy as np

import src.config as cfg
from src.engines.base import BaseACLEngine
from src.runtime.context import LetterboxParams


class FaceDetectorEngine(BaseACLEngine):
    """Global face detection on full-frame YUV420P inputs."""

    def __init__(self, model_path: str, conf_thresh: float, nms_thresh: float, use_aipp: bool = False):
        super().__init__(model_path)
        self.conf_thresh = conf_thresh
        self.nms_thresh = nms_thresh
        self.use_aipp = use_aipp
        self.input_w = cfg.FACE_INPUT_W
        self.input_h = cfg.FACE_INPUT_H
        self.steps = cfg.RETINAFACE_STEPS
        self.min_sizes = cfg.RETINAFACE_MIN_SIZES
        self.variances = cfg.RETINAFACE_VARIANCES

    def preprocess_yuv420p(self, y_plane: np.ndarray, u_plane: np.ndarray, v_plane: np.ndarray,
                           frame_shape: tuple[int, int], letterbox: LetterboxParams | None = None) -> tuple[np.ndarray, LetterboxParams]:
        """Prepare NV12 input for RetinaFace models compiled with AIPP."""
        if letterbox is None:
            letterbox = LetterboxParams.from_frame_shape(frame_shape, self.input_w, self.input_h, alignment=2)

        y_resized = cv2.resize(y_plane, (letterbox.resized_width, letterbox.resized_height), interpolation=cv2.INTER_LINEAR)
        chroma_w = letterbox.resized_width // 2
        chroma_h = letterbox.resized_height // 2
        u_resized = cv2.resize(u_plane, (chroma_w, chroma_h), interpolation=cv2.INTER_LINEAR)
        v_resized = cv2.resize(v_plane, (chroma_w, chroma_h), interpolation=cv2.INTER_LINEAR)

        y_canvas = np.full((self.input_h, self.input_w), 16, dtype=np.uint8)
        u_canvas = np.full((self.input_h // 2, self.input_w // 2), 128, dtype=np.uint8)
        v_canvas = np.full((self.input_h // 2, self.input_w // 2), 128, dtype=np.uint8)

        y_canvas[
            letterbox.pad_top:letterbox.pad_top + letterbox.resized_height,
            letterbox.pad_left:letterbox.pad_left + letterbox.resized_width,
        ] = y_resized
        uv_top = letterbox.pad_top // 2
        uv_left = letterbox.pad_left // 2
        u_canvas[uv_top:uv_top + chroma_h, uv_left:uv_left + chroma_w] = u_resized
        v_canvas[uv_top:uv_top + chroma_h, uv_left:uv_left + chroma_w] = v_resized

        uv_interleaved = np.empty((self.input_h // 2, self.input_w), dtype=np.uint8)
        uv_interleaved[:, 0::2] = u_canvas
        uv_interleaved[:, 1::2] = v_canvas
        tensor = np.concatenate([y_canvas.reshape(-1), uv_interleaved.reshape(-1)])
        return tensor, letterbox

    def preprocess_bgr(self, y_plane: np.ndarray, u_plane: np.ndarray, v_plane: np.ndarray,
                       frame_shape: tuple[int, int], letterbox: LetterboxParams | None = None) -> tuple[np.ndarray, LetterboxParams]:
        """Prepare BGR NCHW input for RetinaFace models compiled without AIPP."""
        if letterbox is None:
            letterbox = LetterboxParams.from_frame_shape(frame_shape, self.input_w, self.input_h, alignment=2)

        frame_height, frame_width = frame_shape
        yuv = np.zeros((frame_height * 3 // 2, frame_width), dtype=np.uint8)
        yuv[:frame_height] = y_plane
        yuv[frame_height:frame_height + frame_height // 4] = u_plane.reshape(-1, frame_width)
        yuv[frame_height + frame_height // 4:] = v_plane.reshape(-1, frame_width)
        bgr = cv2.cvtColor(yuv, cv2.COLOR_YUV2BGR_I420)

        resized = cv2.resize(
            bgr,
            (letterbox.resized_width, letterbox.resized_height),
            interpolation=cv2.INTER_LINEAR,
        )
        canvas = np.full((self.input_h, self.input_w, 3), 114, dtype=np.uint8)
        canvas[
            letterbox.pad_top:letterbox.pad_top + letterbox.resized_height,
            letterbox.pad_left:letterbox.pad_left + letterbox.resized_width,
        ] = resized
 
        tensor = canvas.astype(np.float32)
        tensor[:, :, 0] -= 104.0
        tensor[:, :, 1] -= 117.0
        tensor[:, :, 2] -= 123.0
        tensor = tensor.transpose(2, 0, 1).reshape(1, 3, self.input_h, self.input_w)
        return tensor, letterbox

    def detect(self, y_plane: np.ndarray, u_plane: np.ndarray, v_plane: np.ndarray,
                       frame_shape: tuple[int, int]) -> list[dict[str, Any]]:
        if self.use_aipp:
            tensor, letterbox = self.preprocess_yuv420p(y_plane, u_plane, v_plane, frame_shape)
        else:
            tensor, letterbox = self.preprocess_bgr(y_plane, u_plane, v_plane, frame_shape)

        outputs = self.infer([tensor])
        return self.postprocess(outputs, frame_shape, letterbox)

    def postprocess(self, outputs: list[np.ndarray], frame_shape: tuple[int, int],
                    letterbox: LetterboxParams) -> list[dict[str, Any]]:
        loc, conf, landms = self._resolve_outputs(outputs)
        priors = self._generate_priors()

        loc = loc.reshape(-1, 4)
        conf = conf.reshape(-1, conf.shape[-1])
        landms = landms.reshape(-1, landms.shape[-1])

        scores = conf[:, 1] if conf.shape[1] > 1 else conf[:, 0]
        keep = scores > self.conf_thresh
        if not np.any(keep):
            return []

        loc = loc[keep]
        scores = scores[keep]
        landms = landms[keep]
        priors = priors[keep]

        boxes = self._decode_boxes(loc, priors)
        landms = self._decode_landmarks(landms, priors)

        detections = []
        for index, box in enumerate(boxes):
            x1 = np.clip(letterbox.map_x_to_source(box[0]), 0, frame_shape[1] - 1)
            y1 = np.clip(letterbox.map_y_to_source(box[1]), 0, frame_shape[0] - 1)
            x2 = np.clip(letterbox.map_x_to_source(box[2]), 0, frame_shape[1] - 1)
            y2 = np.clip(letterbox.map_y_to_source(box[3]), 0, frame_shape[0] - 1)
            detections.append({
                "bbox": [float(x1), float(y1), float(x2), float(y2)],
                "score": float(scores[index]),
                "landmarks": self._map_landmarks_to_source(landms[index], letterbox, frame_shape),
            })

        keep_indices = self._nms(np.array([d["bbox"] + [d["score"]] for d in detections], dtype=np.float32))
        return [detections[i] for i in keep_indices]

    def _resolve_outputs(self, outputs: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        loc = conf = landms = None
        for output in outputs:
            if output.shape[-1] == 4:
                loc = output
            elif output.shape[-1] == 2 or output.shape[-1] == 1:
                conf = output
            elif output.shape[-1] == 10:
                landms = output
        if loc is None or conf is None or landms is None:
            raise RuntimeError("Unexpected RetinaFace output layout")
        return loc[0], conf[0], landms[0]

    def _generate_priors(self) -> np.ndarray:
        priors = []
        feature_maps = [
            [math.ceil(self.input_h / step), math.ceil(self.input_w / step)]
            for step in self.steps
        ]
        for feature_index, min_sizes in enumerate(self.min_sizes):
            step = self.steps[feature_index]
            fmap_h, fmap_w = feature_maps[feature_index]
            for y in range(fmap_h):
                for x in range(fmap_w):
                    for min_size in min_sizes:
                        s_kx = min_size / self.input_w
                        s_ky = min_size / self.input_h
                        dense_cx = (x + 0.5) * step / self.input_w
                        dense_cy = (y + 0.5) * step / self.input_h
                        priors.append([dense_cx, dense_cy, s_kx, s_ky])
        return np.array(priors, dtype=np.float32)

    def _decode_boxes(self, loc: np.ndarray, priors: np.ndarray) -> np.ndarray:
        boxes = np.concatenate(
            (
                priors[:, :2] + loc[:, :2] * self.variances[0] * priors[:, 2:],
                priors[:, 2:] * np.exp(loc[:, 2:] * self.variances[1]),
            ),
            axis=1,
        )
        boxes[:, :2] -= boxes[:, 2:] / 2
        boxes[:, 2:] += boxes[:, :2]
        boxes[:, [0, 2]] *= self.input_w
        boxes[:, [1, 3]] *= self.input_h
        return boxes

    def _decode_landmarks(self, landms: np.ndarray, priors: np.ndarray) -> np.ndarray:
        decoded = np.concatenate(
            [priors[:, :2] + landms[:, i:i + 2] * self.variances[0] * priors[:, 2:]
             for i in range(0, landms.shape[1], 2)],
            axis=1,
        )
        decoded[:, 0::2] *= self.input_w
        decoded[:, 1::2] *= self.input_h
        return decoded

    def _map_landmarks_to_source(self, landms: np.ndarray, letterbox: LetterboxParams,
                                 frame_shape: tuple[int, int]) -> list[dict[str, float]]:
        mapped = []
        for index in range(0, len(landms), 2):
            x = np.clip(letterbox.map_x_to_source(landms[index]), 0, frame_shape[1] - 1)
            y = np.clip(letterbox.map_y_to_source(landms[index + 1]), 0, frame_shape[0] - 1)
            mapped.append({"x": float(x), "y": float(y)})
        return mapped

    def _nms(self, dets: np.ndarray) -> list[int]:
        x1 = dets[:, 0]
        y1 = dets[:, 1]
        x2 = dets[:, 2]
        y2 = dets[:, 3]
        scores = dets[:, 4]

        areas = (x2 - x1 + 1) * (y2 - y1 + 1)
        order = scores.argsort()[::-1]
        keep = []

        while order.size > 0:
            i = order[0]
            keep.append(int(i))
            xx1 = np.maximum(x1[i], x1[order[1:]])
            yy1 = np.maximum(y1[i], y1[order[1:]])
            xx2 = np.minimum(x2[i], x2[order[1:]])
            yy2 = np.minimum(y2[i], y2[order[1:]])

            w = np.maximum(0.0, xx2 - xx1 + 1)
            h = np.maximum(0.0, yy2 - yy1 + 1)
            inter = w * h
            ovr = inter / (areas[i] + areas[order[1:]] - inter)
            inds = np.where(ovr <= self.nms_thresh)[0]
            order = order[inds + 1]

        return keep
