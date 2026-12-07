"""RTMPoseBatch using C++ preprocess for maximum performance."""
from __future__ import annotations

import numpy as np
from .rtmpose import RTMPose
from .post_processings import convert_coco_to_openpose
from ...cpp.preprocess_wrapper import PreprocessBuffer

DYNAMIC_BATCHES = (1, 2, 4, 8)


class RTMPoseBatchCpp(RTMPose):
    """RTMPoseBatch with C++ parallel preprocess (GIL-free warpAffine)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._is_dyn = None
        self._buf = None  # initialized after init()

    def init(self):
        super().init()
        self._buf = PreprocessBuffer(
            max_batch=8,
            out_w=self.model_input_size[0],
            out_h=self.model_input_size[1],
            mean=self.mean, std=self.std)

    def _check_dynamic(self):
        if self._is_dyn is None:
            import acl
            _, ret = acl.mdl.get_input_index_by_name(
                self._model_desc, "ascend_mbatch_shape_data")
            self._is_dyn = (ret == 0)
        return self._is_dyn

    def __call__(self, image: np.ndarray, bboxes: list = []):
        if len(bboxes) == 0:
            bboxes = [[0, 0, image.shape[1], image.shape[0]]]

        # C++ parallel preprocess with pre-allocated buffers
        imgs, centers, scales = self._buf(image, bboxes)
        N = len(bboxes)

        if self._check_dynamic():
            batch = next((b for b in DYNAMIC_BATCHES if b >= N), DYNAMIC_BATCHES[-1])
            inp = imgs  # already (N, 3, H, W)
            if batch > N:
                pad = np.zeros((batch - N, *inp.shape[1:]), dtype=np.float32)
                inp = np.concatenate([inp, pad], axis=0)
            outputs = self.model._execute_with_dynamic_batch_size([inp], batch)
            keypoints, scores = [], []
            for i in range(N):
                kpts, score = self.postprocess(
                    [outputs[0][i:i+1], outputs[1][i:i+1]], centers[i], scales[i])
                keypoints.append(kpts)
                scores.append(score)
        else:
            keypoints, scores = [], []
            for i in range(N):
                out = self.infer([imgs[i:i+1]])
                kpts, score = self.postprocess(out, centers[i], scales[i])
                keypoints.append(kpts)
                scores.append(score)

        keypoints = np.concatenate(keypoints, axis=0)
        scores = np.concatenate(scores, axis=0)
        if self.to_openpose:
            keypoints, scores = convert_coco_to_openpose(keypoints, scores)
        return keypoints, scores
