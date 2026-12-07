"""RTMPose multi-thread pipeline: det/preprocess overlaps with NPU inference."""
from __future__ import annotations

import queue
import threading

import cv2
import acl
import numpy as np

from .rtmpose_batch_aipp import RTMPoseBatchAipp
from .rtmpose import RTMPose


class RTMPosePipeline:
    """Wraps RTMPose or RTMPoseBatchAipp with a background InferThread.

    PrepThread (caller) does det+preprocess and puts tensors in _infer_q.
    InferThread does NPU execute+postprocess and puts results in _result_q.
    This allows det+preprocess of frame N+1 to overlap with NPU of frame N.

    ACL constraint: InferThread calls acl.rt.set_context(context) before any ACL op.
    """

    def __init__(self, pose, context):
        self._pose = pose
        self._context = context
        self._infer_q: queue.Queue = queue.Queue(maxsize=2)
        self._result_q: queue.Queue = queue.Queue(maxsize=2)
        self._last_infer_error: str | None = None
        self._thread = threading.Thread(target=self._infer_loop, daemon=True)
        self._thread.start()

    def _infer_loop(self):
        acl.rt.set_device(0)
        ret = acl.rt.set_context(self._context)
        print(f'[RTMPosePipeline] InferThread set_device+set_context ret={ret}', flush=True)
        stream, ret = acl.rt.create_stream_with_config(0, 0x1 | 0x2)  # FAST_LAUNCH|FAST_SYNC
        if ret != 0:
            raise RuntimeError(f'create_stream failed: {ret}')
        try:
            while True:
                item = self._infer_q.get()
                if item is None:
                    break
                inp, batch, N, centers, scales = item
                try:
                    if N == 0:
                        self._last_infer_error = None
                        self._result_q.put((np.zeros((0, 17, 2)), np.zeros((0, 17))))
                        continue
                    if isinstance(self._pose, RTMPoseBatchAipp):
                        result = self._pose._infer_from_batch(inp, batch, N, centers, scales, stream=stream)
                    else:
                        keypoints, scores = [], []
                        for tensor, center, scale in zip(inp, centers, scales):
                            outputs = self._pose.infer([tensor])
                            kpts, score = self._pose.postprocess(outputs, center, scale)
                            keypoints.append(kpts); scores.append(score)
                        result = (np.concatenate(keypoints), np.concatenate(scores))
                    self._last_infer_error = None
                    self._result_q.put(result)
                except Exception as e:
                    print(f'[RTMPosePipeline] InferThread error: {e}', flush=True)
                    self._last_infer_error = repr(e)
                    self._result_q.put(None)
        finally:
            acl.rt.destroy_stream(stream)

    def submit(self, nv12: np.ndarray, shape: tuple, bboxes: list):
        """Preprocess on calling thread, submit NPU work to InferThread (non-blocking)."""
        if not bboxes:
            self._infer_q.put(([], 0, 0, [], []))
            return
        if isinstance(self._pose, RTMPoseBatchAipp):
            tensors, centers, scales = self._pose._preprocess(nv12, shape, bboxes)
            inp, batch, N = self._pose._build_batch_input(tensors, force_max_batch=True)
        else:
            # RTMPose: decode NV12→BGR on main thread, preprocess per bbox
            src_h, src_w = shape
            nv12_2d = nv12.reshape(src_h * 3 // 2, src_w)
            bgr = cv2.cvtColor(nv12_2d, cv2.COLOR_YUV2BGR_NV12)
            results = [self._pose.preprocess(bgr, bb) for bb in bboxes]
            inp = [r[0] for r in results]
            centers = [r[1] for r in results]
            scales = [r[2] for r in results]
            batch, N = len(inp), len(inp)
        self._infer_q.put((inp, batch, N, centers, scales))

    def get_result(self, timeout: float = 1.0):
        """Block until InferThread delivers result."""
        return self._result_q.get(timeout=timeout)

    def release(self):
        self._infer_q.put(None)
        self._thread.join(timeout=2.0)
