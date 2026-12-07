import cv2
import numpy as np

from ..base import BaseACLEngine


class RTMDet(BaseACLEngine):

    def __init__(self,
                 onnx_model: str,
                 model_input_size: tuple = (320, 320),
                 mode: str = 'human',
                 score_thr: float = 0.25,
                 aipp_mode: bool = False,
                 backend: str = 'ascend',
                 device: str = 'npu'):
        super().__init__(onnx_model, device_id=0)
        self.model_input_size = model_input_size  # (W, H)
        self.score_thr = score_thr
        self.aipp_mode = aipp_mode
        print(f'load {onnx_model} with {backend} backend, aipp={aipp_mode}')

    def __call__(self, image: np.ndarray):
        inp, scale = self.preprocess(image)
        outputs = self.infer([inp])
        return self.postprocess(outputs, scale)

    def preprocess(self, img: np.ndarray):
        w, h = self.model_input_size
        size = max(w, h)
        scale = size / max(img.shape[0], img.shape[1])
        nh, nw = int(img.shape[0] * scale), int(img.shape[1] * scale)
        canvas = np.full((size, size, 3), 114, dtype=np.uint8)
        canvas[:nh, :nw] = cv2.resize(img, (nw, nh))
        if self.aipp_mode:
            # AIPP handles color conversion + normalization on NPU
            return np.ascontiguousarray(canvas, dtype=np.uint8), scale
        inp = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        return inp.transpose(2, 0, 1)[None], scale  # (1,3,H,W), scale

    def call_nv12(self, nv12: np.ndarray, shape: tuple) -> np.ndarray:
        """AIPP path: letterbox-resize NV12 to model input size, infer directly."""
        src_h, src_w = shape
        dst_w, dst_h = self.model_input_size
        scale = min(dst_w / src_w, dst_h / src_h)
        rw = max(2, int(src_w * scale) & ~1)
        rh = max(2, int(src_h * scale) & ~1)
        y = nv12[:src_h * src_w].reshape(src_h, src_w)
        uv = nv12[src_h * src_w:].reshape(src_h // 2, src_w)
        # split interleaved UV, resize separately, re-interleave
        u = uv[:, 0::2]; v = uv[:, 1::2]
        y_canvas = np.full((dst_h, dst_w), 16, dtype=np.uint8)
        uv_canvas = np.full((dst_h // 2, dst_w), 128, dtype=np.uint8)
        y_canvas[:rh, :rw] = cv2.resize(y, (rw, rh))
        u_r = cv2.resize(u, (rw // 2, rh // 2))
        v_r = cv2.resize(v, (rw // 2, rh // 2))
        uv_canvas[:rh // 2, :rw:2] = u_r
        uv_canvas[:rh // 2, 1:rw:2] = v_r
        tensor = np.concatenate([y_canvas.reshape(-1), uv_canvas.reshape(-1)])
        outputs = self.infer([tensor])
        return self.postprocess(outputs, scale)

    def postprocess(self, outputs, scale: float) -> np.ndarray:
        dets = outputs[0][0]    # (N, 5): x1,y1,x2,y2,score
        labels = outputs[1][0]  # (N,)
        mask = (dets[:, 4] > self.score_thr) & (labels == 0)
        boxes = dets[mask, :4] / scale
        return boxes.astype(np.float32)
