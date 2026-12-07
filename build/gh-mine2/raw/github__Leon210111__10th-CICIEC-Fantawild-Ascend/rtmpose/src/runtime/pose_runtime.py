from __future__ import annotations

import asyncio
import json
import os
import queue
import time
from datetime import datetime
from typing import Any

import cv2
import numpy as np

import src.config as cfg
from src.engines import Body, WholeBody3d
from src.visualization import draw_skeleton
from src.runtime.context import RuntimeState


def _normalize_nv12_planes(
    y: np.ndarray,
    uv: np.ndarray,
    shape_hint: tuple[int, ...],
) -> tuple[np.ndarray, np.ndarray, tuple[int, int]]:
    """Align Y/UV flat buffers so len(Y)=h*w, len(UV)=(h//2)*w for reshape (h*3//2, w)."""
    y = np.ascontiguousarray(y, dtype=np.uint8)
    uv = np.ascontiguousarray(uv, dtype=np.uint8)
    if y.ndim != 2:
        raise ValueError("NV12 Y must be 2-D")
    h, w = int(y.shape[0]), int(y.shape[1])
    if h <= 0 or w <= 0 or h % 2 != 0:
        raise ValueError(f"invalid NV12 Y shape ({h}, {w})")

    told = (int(shape_hint[0]), int(shape_hint[1])) if len(shape_hint) >= 2 else (h, w)
    if told != (h, w):
        print(
            f"[WARNING] NV12 shape hint {told[1]}x{told[0]} overridden by Y "
            f"{w}x{h}",
            flush=True,
        )

    need_y = h * w
    need_uv = (h // 2) * w
    yf = y.reshape(-1)
    if yf.size < need_y:
        raise ValueError(
            f"NV12 Y too small: got {yf.size}, need {need_y} for {w}x{h}"
        )
    if yf.size > need_y:
        yf = yf[:need_y].copy()

    uvf = uv.reshape(-1)
    if uvf.size < need_uv:
        uvf = np.concatenate(
            [uvf, np.full(need_uv - uvf.size, 128, dtype=np.uint8)]
        )
    elif uvf.size > need_uv:
        uvf = uvf[:need_uv].copy()

    return yf, uvf, (h, w)


class PosePipelineRuntime:

    def __init__(self, det_model: str, pose_model: str, model_type:str, det_input_size: tuple,
                 pose_input_size: tuple, output_dir: str, kpt_thr: float = cfg.KPT_THR,
                 use_aipp: bool = False):
        self.det_model = det_model
        self.pose_model = pose_model
        self.model_type = model_type
        self.det_input_size = det_input_size
        self.pose_input_size = pose_input_size #note it should be (w,h) to cater for cv2 affine 
        self.output_dir = output_dir
        self.kpt_thr = kpt_thr
        self.use_aipp = use_aipp

        self.state = RuntimeState()
        self.model = None
        self.acl_resource = None
        self._pending_nv12_state = None  # for async pose pipeline
        self._pipeline = None            # RTMPosePipeline when use_aipp=True
        self._pipeline_pending = False   # True after first frame submitted

        self._listeners: set[asyncio.Queue] = set()
        self._state_lock: asyncio.Lock | None = None
        self._json_writer = None
        self._json_file_path = None
        self._json_first_entry = True

    def _ensure_async_state(self):
        if self._state_lock is None:
            self._state_lock = asyncio.Lock()

    def initialize(self):
        from acllite.acllite_resource import AclLiteResource
        from src.engines.pose_estimation.rtmpose_pipeline import RTMPosePipeline
        print("[INFO] Initializing ACL resource...")
        self.acl_resource = AclLiteResource()
        self.acl_resource.init()
        if self.model_type == "body":
            self.model = Body(
                det=self.det_model,
                det_input_size=self.det_input_size,
                pose=self.pose_model,
                pose_input_size=self.pose_input_size,
                aipp_mode=self.use_aipp,
            )
            if self.use_aipp:
                context = self.acl_resource.context
                self._pipeline = RTMPosePipeline(self.model.pose_model, context)
        elif self.model_type == "wholebody3d":
            self.model = WholeBody3d(
                det=self.det_model,
                det_input_size=self.det_input_size,
                pose=self.pose_model,
                pose_input_size=self.pose_input_size,
            )
        else:
            raise NotImplementedError
        self.state.is_running = True
        print("[INFO] PosePipelineRuntime initialized")

    async def shutdown(self):
        self._ensure_async_state()
        async with self._state_lock:
            self.state.is_running = False
            self.state.is_processing = False
            self._close_output()
        if self.model:
            self.model.release()
            self.model = None
        if self.acl_resource:
            del self.acl_resource
            self.acl_resource = None
        print("[INFO] Runtime released")

    def register_listener(self, maxsize: int = 8) -> asyncio.Queue:
        q = asyncio.Queue(maxsize=maxsize)
        self._listeners.add(q)
        return q

    def unregister_listener(self, q: asyncio.Queue):
        self._listeners.discard(q)

    async def publish(self, message: dict[str, Any]):
        if not self._listeners:
            return
        payload = dict(message)
        payload.setdefault("timestamp", datetime.now().isoformat())
        for q in list(self._listeners):
            if q.full():
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                continue
 
    async def publish_error(self, message: str):
        await self.publish({"type": "error", "message": message})

    async def start_processing(self, source: str = "websocket"):
        self._ensure_async_state()
        async with self._state_lock:
            if not self.state.is_processing:
                self.state.is_processing = True
                self.state.frame_count = 0
                self.state.start_time = time.time()
                self._init_output()
                print(f"[INFO] Pose processing started via {source}")
        payload = {"type": "status", "status": "processing", "message": "Started"}
        await self.publish(payload)
        return payload

    async def stop_processing(self, source: str = "websocket"):
        self._ensure_async_state()
        async with self._state_lock:
            self.state.is_processing = False
            stats = self._get_stats()
            self._close_output()
        payload = {"type": "status", "status": "stopped", "message": "Stopped", "stats": stats}
        await self.publish(payload)
        return payload

    async def process_bgr_frame(self, frame: np.ndarray, source: str = "websocket") -> dict | None:
        self._ensure_async_state()
        async with self._state_lock:
            if not (self.state.is_running and self.state.is_processing and self.model):
                return None
            if self.model_type == "body":
                keypoints, scores = self.model(frame)
                persons = []
                for kpts, scrs in zip(keypoints, scores):
                    persons.append({
                        "keypoints": [[round(float(x), 2), round(float(y), 2)] for x, y in kpts],
                        "scores": [round(float(s), 4) for s in scrs],
                    })
                output = {
                    "type": "bodyresult",
                    "frame_id": self.state.frame_count,
                    "count": len(persons),
                    "persons": persons,
                    "image_size": {"width": frame.shape[1], "height": frame.shape[0]},
                    "source": source,
                }
            elif self.model_type == 'wholebody3d':
                keypoints, scores, keypoints_simcc, keypoints_2d = self.model(frame)
                persons = []
                for kpts3d, scrs, kpts in zip(keypoints, scores, keypoints_2d):
                    persons.append({
                        "keypoints": [[round(float(x), 2), round(float(y), 2)] for x, y in kpts],
                        "keypoints3d": [[round(float(x), 2), round(float(y), 2), round(float(z), 2)] for x, y, z in kpts3d],
                        "scores": [round(float(s), 4) for s in scrs],
                    })
                output = {
                    "type": "wholebody3dresult",
                    "frame_id": self.state.frame_count,
                    "count": len(persons),
                    "persons": persons,
                    "image_size": {"width": frame.shape[1], "height": frame.shape[0]},
                    "source": source,
                }
            else:
                return None
            self._write_json(output)
            self.state.frame_count += 1
        await self.publish(output)
        return output

    async def process_yuv420p_frame(self, y: np.ndarray, u: np.ndarray, v: np.ndarray,
                                     shape: tuple, source: str = "webrtc") -> dict | None:
        if self.use_aipp:
            # I420 → NV12 (UV re-interleave only, no color conversion)
            h, w = shape
            uv = np.empty((h // 2, w), dtype=np.uint8)
            uv[:, 0::2] = u.reshape(h // 2, w // 2)
            uv[:, 1::2] = v.reshape(h // 2, w // 2)
            return await self._process_nv12_aipp(y, uv, shape, source)
        h, w = shape
        i420 = np.zeros(h * w * 3 // 2, dtype=np.uint8)
        i420[:h * w] = y.reshape(-1)
        i420[h * w:h * w + h * w // 4] = u.reshape(-1)
        i420[h * w + h * w // 4:] = v.reshape(-1)
        bgr = cv2.cvtColor(i420.reshape(h * 3 // 2, w), cv2.COLOR_YUV2BGR_I420)
        return await self.process_bgr_frame(bgr, source=source)

    async def process_nv12_frame(self, y: np.ndarray, uv: np.ndarray,
                                  shape: tuple, source: str = "webrtc") -> dict | None:
        """NV12 fast path: feed directly to AIPP models (no CPU color conversion).
        Falls back to BGR conversion when aipp_mode is off (for debugging).
        """
        y_arr = np.ascontiguousarray(y)
        if y_arr.ndim != 2:
            raise ValueError("NV12 Y must be 2-D")
        shape = (int(y_arr.shape[0]), int(y_arr.shape[1]))

        if getattr(self, 'use_aipp', False):
            return await self._process_nv12_aipp(y_arr, uv, shape, source)
        # fallback: reconstruct BGR for non-AIPP path
        yf, uvf, (h, w) = _normalize_nv12_planes(y_arr, uv, shape)
        nv12 = np.concatenate([yf, uvf])
        need = h * w * 3 // 2
        if nv12.size != need:
            raise ValueError(f"NV12 packed size {nv12.size} != expected {need} for {w}x{h}")
        bgr = cv2.cvtColor(nv12.reshape(h * 3 // 2, w), cv2.COLOR_YUV2BGR_NV12)
        return await self.process_bgr_frame(bgr, source=source)

    async def _process_nv12_aipp(self, y: np.ndarray, uv: np.ndarray,
                                   shape: tuple, source: str) -> dict | None:
        """AIPP path: det on calling thread, NPU in InferThread (1-frame pipeline)."""
        self._ensure_async_state()
        err_msg: str | None = None
        output: dict | None = None
        async with self._state_lock:
            if not (self.state.is_running and self.state.is_processing and self.model):
                return None
            y_arr = np.ascontiguousarray(y)
            if y_arr.ndim != 2:
                raise ValueError("NV12 Y must be 2-D")
            shape = (int(y_arr.shape[0]), int(y_arr.shape[1]))
            yf, uvf, (h, w) = _normalize_nv12_planes(y_arr, uv, shape)
            nv12 = np.concatenate([yf, uvf])

            if self._pipeline is not None:
                # Det on main thread, then submit preprocess+NPU to InferThread
                bboxes = self.model.det_model.call_nv12(nv12, shape)
                if len(bboxes) == 0:
                    bboxes_list = []
                else:
                    bboxes_list = list(bboxes)
                self._pipeline.submit(nv12, shape, bboxes_list)

                if not self._pipeline_pending:
                    # First frame: no result yet, 1-frame latency
                    self._pipeline_pending = True
                    return None

                try:
                    result = self._pipeline.get_result()
                except queue.Empty:
                    err_msg = "Pose pipeline timed out waiting for NPU result"
                    result = None
                if err_msg is None:
                    if result is None:
                        detail = getattr(self._pipeline, "_last_infer_error", None)
                        err_msg = (
                            detail
                            if detail
                            else "Pose pipeline returned no result (internal error)"
                        )
                    elif not isinstance(result, tuple) or len(result) != 2:
                        err_msg = f"Pose pipeline invalid result type: {type(result).__name__}"
                    else:
                        keypoints, scores = result[0], result[1]
            else:
                raw = self.model.call_nv12(nv12, shape)
                if raw is None:
                    err_msg = "model.call_nv12 returned None"
                elif not isinstance(raw, tuple) or len(raw) != 2:
                    err_msg = f"model.call_nv12 invalid return: {type(raw).__name__}"
                else:
                    keypoints, scores = raw[0], raw[1]

            if err_msg is None:
                persons = []
                for kpts, scrs in zip(keypoints, scores):
                    persons.append({
                        "keypoints": [[round(float(x), 2), round(float(y_), 2)] for x, y_ in kpts],
                        "scores": [round(float(s), 4) for s in scrs],
                    })
                output = {
                    "type": "bodyresult",
                    "frame_id": self.state.frame_count,
                    "count": len(persons),
                    "persons": persons,
                    "image_size": {"width": w, "height": h},
                    "source": source,
                }
                self._write_json(output)
                self.state.frame_count += 1
        if err_msg:
            await self.publish_error(err_msg)
            return None
        await self.publish(output)
        return output

    # async def process_yuv420p_frame_aipp(self, y: np.ndarray, u: np.ndarray, v: np.ndarray,
    #                                       shape: tuple, source: str = "webrtc") -> dict | None:
    #     """Direct YUV420p path for AIPP models — skips BGR conversion."""
    #     self._ensure_async_state()
    #     async with self._state_lock:
    #         if not (self.state.is_running and self.state.is_processing and self.model):
    #             return None

    #         keypoints, scores = self.model.call_yuv420p(y, u, v, shape)
    #         h, w = shape
    #         persons = []
    #         for kpts, scrs in zip(keypoints, scores):
    #             persons.append({
    #                 "keypoints": [[round(float(x), 2), round(float(y), 2)] for x, y in kpts],
    #                 "scores": [round(float(s), 4) for s in scrs],
    #             })
    #         output = {
    #             "type": "result",
    #             "frame_id": self.state.frame_count,
    #             "count": len(persons),
    #             "persons": persons,
    #             "image_size": {"width": w, "height": h},
    #             "source": source,
    #         }
    #         self._write_json(output)
    #         self.state.frame_count += 1

    #     await self.publish(output)
    #     return output

    def _get_stats(self):
        elapsed = time.time() - self.state.start_time if self.state.start_time else 0.0
        return {
            "frames_processed": self.state.frame_count,
            "elapsed_seconds": round(elapsed, 2),
            "fps": round(self.state.frame_count / elapsed, 2) if elapsed > 0 else 0.0,
        }

    def _init_output(self):
        os.makedirs(self.output_dir, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        self._json_file_path = os.path.join(self.output_dir, f"pose_{ts}.json")
        self._json_writer = open(self._json_file_path, "w", encoding="utf-8")
        self._json_writer.write("[\n")
        self._json_first_entry = True

    def _close_output(self):
        if self._json_writer:
            self._json_writer.write("\n]\n")
            self._json_writer.close()
            self._json_writer = None

    
    # use for local json output
    def _write_json(self, record: dict):
        if not self._json_writer:
            return
        if not self._json_first_entry:
            self._json_writer.write(",\n")
        self._json_writer.write(json.dumps(record, ensure_ascii=False))
        self._json_first_entry = False
