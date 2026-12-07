"""RTMPose with dynamic batch + parallel preprocess optimization."""
from __future__ import annotations

import numpy as np
from concurrent.futures import ThreadPoolExecutor

from .rtmpose import RTMPose
from .post_processings import convert_coco_to_openpose

DYNAMIC_BATCHES = (1, 2, 4, 8)


class RTMPoseBatch(RTMPose):
    """Drop-in replacement for RTMPose with:
    - Parallel CPU preprocess (ThreadPoolExecutor)
    - Dynamic batch NPU inference (requires dynamic1248 .om model)
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._executor = ThreadPoolExecutor(max_workers=4)
        self._is_dyn = None  # cached after first init()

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

        # parallel preprocess
        def _pre(b):
            return self.preprocess(image, b)
        results = list(self._executor.map(_pre, bboxes))
        imgs, centers, scales = zip(*results)
        N = len(imgs)

        if self._check_dynamic():
            batch = next((b for b in DYNAMIC_BATCHES if b >= N), DYNAMIC_BATCHES[-1])
            inp = np.concatenate(imgs, axis=0)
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
                out = self.infer([imgs[i]])
                kpts, score = self.postprocess(out, centers[i], scales[i])
                keypoints.append(kpts)
                scores.append(score)

        keypoints = np.concatenate(keypoints, axis=0)
        scores = np.concatenate(scores, axis=0)

        if self.to_openpose:
            keypoints, scores = convert_coco_to_openpose(keypoints, scores)

        return keypoints, scores

    def release(self):
        self._executor.shutdown(wait=False)
        super().release()
