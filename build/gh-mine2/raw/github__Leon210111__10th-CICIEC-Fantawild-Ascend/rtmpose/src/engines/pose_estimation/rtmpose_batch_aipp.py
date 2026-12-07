"""RTMPose dynamic batch with NV12 AIPP input — no BGR round-trip."""
from __future__ import annotations

import cv2
import numpy as np
from concurrent.futures import ThreadPoolExecutor

import acl

from .rtmpose import RTMPose
from .pre_processings import bbox_xyxy2cs, get_warp_matrix
from .post_processings import convert_coco_to_openpose

DYNAMIC_BATCHES = (1, 2, 4, 8)


def _adjust_scale_for_dst(scale: np.ndarray, dst_w: int, dst_h: int) -> np.ndarray:
    aspect_ratio = dst_w / dst_h
    b_w, b_h = scale[0], scale[1]
    if b_w > b_h * aspect_ratio:
        return np.array([b_w, b_w / aspect_ratio], dtype=np.float32)
    return np.array([b_h * aspect_ratio, b_h], dtype=np.float32)


def _warp_nv12_patch_to_dst(
    y_plane: np.ndarray,
    uv_plane: np.ndarray,
    warp_mat: np.ndarray,
    dst_w: int,
    dst_h: int,
) -> np.ndarray:
    """NV12 warp to model input WxH (must match ATC / .om AIPP preprocess)."""
    y_patch = cv2.warpAffine(y_plane, warp_mat, (dst_w, dst_h),
                             flags=cv2.INTER_LINEAR,
                             borderMode=cv2.BORDER_CONSTANT, borderValue=16)
    warp_uv = warp_mat.copy()
    warp_uv[:, 2] *= 0.5
    u = uv_plane[:, 0::2]
    v = uv_plane[:, 1::2]
    u_patch = cv2.warpAffine(u, warp_uv, (dst_w // 2, dst_h // 2),
                             flags=cv2.INTER_LINEAR,
                             borderMode=cv2.BORDER_CONSTANT, borderValue=128)
    v_patch = cv2.warpAffine(v, warp_uv, (dst_w // 2, dst_h // 2),
                             flags=cv2.INTER_LINEAR,
                             borderMode=cv2.BORDER_CONSTANT, borderValue=128)
    uv_patch = np.empty((dst_h // 2, dst_w), dtype=np.uint8)
    uv_patch[:, 0::2] = u_patch
    uv_patch[:, 1::2] = v_patch
    return np.concatenate([y_patch.reshape(-1), uv_patch.reshape(-1)])


class RTMPoseBatchAipp(RTMPose):
    """Dynamic batch RTMPose with NV12 AIPP input.

    Preprocess: warpAffine directly on Y/UV planes — no BGR conversion.
    Inference: dynamic batch NPU call (requires dynamic1248 .om model).
    Async API: submit_nv12() / wait_nv12() for preprocess/NPU overlap.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._executor = ThreadPoolExecutor(max_workers=4)
        self._is_dyn = None
        self._stream = None  # created after init()

    def init(self):
        super().init()
        self._stream, ret = acl.rt.create_stream()
        if ret != 0:
            raise RuntimeError(f"acl.rt.create_stream failed: {ret}")

    def _check_dynamic(self):
        if self._is_dyn is None:
            _, ret = acl.mdl.get_input_index_by_name(
                self._model_desc, "ascend_mbatch_shape_data")
            self._is_dyn = (ret == 0)
        return self._is_dyn

    def _preprocess(self, nv12: np.ndarray, shape: tuple, bboxes: list):
        dst_w = int(self.model_input_size[0])
        dst_h = int(self.model_input_size[1])
        src_h, src_w = shape
        y_plane = nv12[:src_h * src_w].reshape(src_h, src_w)
        uv_plane = nv12[src_h * src_w:].reshape(src_h // 2, src_w)

        def _pre(bbox):
            center, scale = bbox_xyxy2cs(np.array(bbox), padding=1.25)
            scale = _adjust_scale_for_dst(scale, dst_w, dst_h)
            warp_mat = get_warp_matrix(center, scale, rot=0, output_size=(dst_w, dst_h))
            tensor = _warp_nv12_patch_to_dst(y_plane, uv_plane, warp_mat, dst_w, dst_h)
            return tensor, center, scale

        results = list(self._executor.map(_pre, bboxes))
        if not results:
            return (), (), ()
        tensors, centers, scales = zip(*results)
        return tensors, centers, scales

    def _build_batch_input(self, tensors, force_max_batch=False):
        N = len(tensors)
        batch = DYNAMIC_BATCHES[-1] if force_max_batch else next((b for b in DYNAMIC_BATCHES if b >= N), DYNAMIC_BATCHES[-1])
        inp = np.stack(tensors, axis=0)
        if batch > N:
            pad = np.zeros((batch - N, inp.shape[1]), dtype=np.uint8)
            inp = np.concatenate([inp, pad], axis=0)
        return inp, batch, N

    def submit_nv12(self, nv12: np.ndarray, shape: tuple, bboxes: list = []):
        """Preprocess + submit async NPU inference. Returns state for wait_nv12()."""
        src_h, src_w = shape
        if len(bboxes) == 0:
            bboxes = [[0, 0, src_w, src_h]]

        tensors, centers, scales = self._preprocess(nv12, shape, bboxes)
        N = len(tensors)

        if self._check_dynamic():
            inp, batch, N = self._build_batch_input(tensors)
            ret = self.model._gen_input_dataset([inp])
            if ret != 0:
                raise RuntimeError("_gen_input_dataset failed")
            self.model._set_dynamic_batch_size(batch)
            ret = acl.mdl.execute_async(self.model._model_id,
                                        self.model._input_dataset,
                                        self.model._output_dataset,
                                        self._stream)
            if ret != 0:
                raise RuntimeError(f"execute_async failed: {ret}")
            return centers, scales, N, batch, True
        else:
            # static: just store tensors for sequential sync inference in wait
            return centers, scales, N, tensors, False

    def wait_nv12(self, state: tuple):
        """Sync stream + postprocess. Call after submit_nv12()."""
        centers, scales, N, extra, is_dynamic = state
        keypoints, scores = [], []

        if is_dynamic:
            acl.rt.synchronize_stream(self._stream)
            outputs = self.model._output_dataset_to_numpy()
            self.model._release_dataset(self.model._input_dataset)
            self.model._input_dataset = None
            for i in range(N):
                kpts, score = self.postprocess(
                    [outputs[0][i:i+1], outputs[1][i:i+1]], centers[i], scales[i])
                keypoints.append(kpts)
                scores.append(score)
        else:
            tensors = extra
            for i in range(N):
                out = self.infer([tensors[i]])
                kpts, score = self.postprocess(out, centers[i], scales[i])
                keypoints.append(kpts)
                scores.append(score)

        keypoints = np.concatenate(keypoints, axis=0)
        scores = np.concatenate(scores, axis=0)
        if self.to_openpose:
            keypoints, scores = convert_coco_to_openpose(keypoints, scores)
        return keypoints, scores

    def call_nv12(self, nv12: np.ndarray, shape: tuple, bboxes: list = []):
        """Synchronous convenience wrapper (no overlap)."""
        state = self.submit_nv12(nv12, shape, bboxes)
        return self.wait_nv12(state)

    def _infer_from_batch(self, inp, batch, N, centers, scales, stream=None):
        """Execute dynamic batch inference. Uses provided stream or creates a temporary one."""
        own_stream = stream is None
        if own_stream:
            stream, ret = acl.rt.create_stream()
            if ret != 0:
                raise RuntimeError(f"create_stream failed: {ret}")
        try:
            self.model._gen_input_dataset([inp])
            self.model._set_dynamic_batch_size(batch)
            ret = acl.mdl.execute_async(self.model._model_id,
                                        self.model._input_dataset,
                                        self.model._output_dataset,
                                        stream)
            if ret != 0:
                raise RuntimeError(f"execute_async failed: {ret}")
            acl.rt.synchronize_stream(stream)
            outputs = self.model._output_dataset_to_numpy()
            self.model._release_dataset(self.model._input_dataset)
            self.model._input_dataset = None
        finally:
            if own_stream:
                acl.rt.destroy_stream(stream)
        keypoints, scores = [], []
        for i in range(N):
            kpts, score = self.postprocess(
                [outputs[0][i:i+1], outputs[1][i:i+1]], centers[i], scales[i])
            keypoints.append(kpts)
            scores.append(score)
        keypoints = np.concatenate(keypoints, axis=0)
        scores = np.concatenate(scores, axis=0)
        if self.to_openpose:
            keypoints, scores = convert_coco_to_openpose(keypoints, scores)
        return keypoints, scores

    def release(self):
        if self._stream is not None:
            acl.rt.destroy_stream(self._stream)
            self._stream = None
        self._executor.shutdown(wait=False)
        super().release()

