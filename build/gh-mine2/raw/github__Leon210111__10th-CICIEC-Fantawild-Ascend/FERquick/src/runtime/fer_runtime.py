"""Shared FER runtime."""

from __future__ import annotations

import asyncio
import json
import os
import time
from datetime import datetime
from typing import Any

import cv2
import numpy as np

import src.config as cfg
from src.dvpp import DvppFaceCropper, yuv420p_to_nv12
from src.engines import EmotionClassifierEngine, FaceDetectorEngine
from src.runtime.context import RuntimeState


class FERPipelineRuntime:
    """Shared runtime for WebRTC, WebSocket and local FER modes."""

    def __init__(
        self,
        face_model_path: str,
        emotion_model_path: str,
        face_conf_thresh: float,
        face_nms_thresh: float,
        max_faces_per_frame: int,
        output_dir: str,
    ):
        self.face_model_path = face_model_path
        self.emotion_model_path = emotion_model_path
        self.face_conf_thresh = face_conf_thresh
        self.face_nms_thresh = face_nms_thresh
        self.max_faces_per_frame = max_faces_per_frame
        self.output_dir = output_dir

        self.state = RuntimeState()
        self.face_engine = None
        self.emotion_engine = None
        self.acl_resource = None
        self.dvpp_cropper = None

        self.json_writer = None
        self.json_file_path = None
        self._json_first_entry = True
        self._listeners: set[asyncio.Queue] = set()
        self._state_lock: asyncio.Lock | None = None

    def _ensure_async_state(self):
        if self._state_lock is None:
            # All live/local entrypoints share one runtime instance. The lock
            # serializes start/stop, file writes and model access across tasks.
            self._state_lock = asyncio.Lock()

    def initialize(self):
        from acllite.acllite_resource import AclLiteResource

        print("[INFO] Initializing ACL resource...")
        self.acl_resource = AclLiteResource()
        self.acl_resource.init()

        self.face_engine = FaceDetectorEngine(
            model_path=self.face_model_path,
            conf_thresh=self.face_conf_thresh,
            nms_thresh=self.face_nms_thresh,
            use_aipp=cfg.FACE_MODEL_USES_AIPP,
        )
        self.face_engine.init()

        self.emotion_engine = EmotionClassifierEngine(
            model_path=self.emotion_model_path,
            labels=cfg.EMOTION_LABELS,
            use_aipp=cfg.EMOTION_MODEL_USES_AIPP,
        )
        self.emotion_engine.init()

        self.dvpp_cropper = DvppFaceCropper(self.acl_resource)
        self.state.is_running = True

    async def shutdown(self):
        self._ensure_async_state()
        async with self._state_lock:
            self.state.is_running = False
            self.state.is_processing = False
            self._close_output()

        if self.face_engine:
            self.face_engine.release()
            self.face_engine = None
        if self.emotion_engine:
            self.emotion_engine.release()
            self.emotion_engine = None
        if self.dvpp_cropper:
            self.dvpp_cropper.destroy()
            self.dvpp_cropper = None
        if self.acl_resource:
            del self.acl_resource
            self.acl_resource = None
        print("[INFO] Runtime released")

    def register_listener(self, maxsize: int = 8) -> asyncio.Queue:
        queue = asyncio.Queue(maxsize=maxsize)
        self._listeners.add(queue)
        return queue

    def unregister_listener(self, queue: asyncio.Queue):
        self._listeners.discard(queue)

    async def publish(self, message: dict[str, Any]):
        if not self._listeners:
            return
        payload = dict(message)
        payload.setdefault("timestamp", datetime.now().isoformat())
        for queue in list(self._listeners):
            if queue.full():
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                queue.put_nowait(payload)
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
                print(f"[INFO] FER processing started via {source}")
        payload = {"type": "status", "status": "processing", "message": "Started"}
        await self.publish(payload)
        return payload

    async def stop_processing(self, source: str = "websocket"):
        self._ensure_async_state()
        async with self._state_lock:
            self.state.is_processing = False
            stats = self._get_stats()
            self._close_output()
            print(f"[INFO] FER processing stopped via {source}. Stats: {stats}")
        payload = {"type": "status", "status": "stopped", "message": "Stopped", "stats": stats}
        await self.publish(payload)
        return payload

    async def process_yuv420p_frame(self, y_plane: np.ndarray, u_plane: np.ndarray, v_plane: np.ndarray,
                                    frame_shape: tuple[int, int], source: str = "webrtc") -> dict[str, Any] | None:
        self._ensure_async_state()
        async with self._state_lock:
            if not (self.state.is_running and self.state.is_processing and self.face_engine and self.emotion_engine):
                return None

            frame_id = self.state.frame_count
            detections = self.face_engine.detect(y_plane, u_plane, v_plane, frame_shape)
            nv12_frame = yuv420p_to_nv12(y_plane, u_plane, v_plane) if detections else None

            faces = []
            for detection in detections[: self.max_faces_per_frame]:
                roi_nv12 = self.dvpp_cropper.crop_face(
                    nv12_frame,
                    frame_width=frame_shape[1],
                    frame_height=frame_shape[0],
                    bbox=detection["bbox"],
                    output_width=cfg.EMOTION_INPUT_W,
                    output_height=cfg.EMOTION_INPUT_H,
                )
                emotion = self.emotion_engine.classify_nv12(roi_nv12)
                faces.append({
                    "bbox": [round(float(x), 2) for x in detection["bbox"]],
                    "face_score": round(float(detection["score"]), 4),
                    "landmarks": detection["landmarks"],
                    "emotion": {
                        "label": emotion["label"],
                        "label_index": emotion["label_index"],
                        "score": round(float(emotion["score"]), 4),
                        "scores": [round(float(x), 6) for x in emotion["scores"]],
                    },
                })

            output = {
                "type": "result",
                "frame_id": frame_id,
                "count": len(faces),
                "faces": faces,
                "image_size": {"width": frame_shape[1], "height": frame_shape[0]},
                "source": source,
            }
            self._write_json(output)
            self.state.frame_count += 1
            stats = self._get_stats()

        await self.publish(output)
        if self.state.frame_count % 30 == 0:
            print(f"[INFO] Frame {self.state.frame_count}, FPS: {stats['fps']}")
        return output

    async def process_bgr_frame(self, frame: np.ndarray, source: str = "local") -> dict[str, Any] | None:
        if frame is None:
            return None
        i420 = cv2.cvtColor(frame, cv2.COLOR_BGR2YUV_I420)
        height, width = frame.shape[:2]
        flat = i420.reshape(-1)
        y_size = width * height
        uv_size = y_size // 4
        y_plane = flat[:y_size].reshape(height, width)
        u_plane = flat[y_size:y_size + uv_size].reshape(height // 2, width // 2)
        v_plane = flat[y_size + uv_size:].reshape(height // 2, width // 2)
        return await self.process_yuv420p_frame(y_plane, u_plane, v_plane, (height, width), source=source)

    def _get_stats(self):
        elapsed = time.time() - self.state.start_time if self.state.start_time else 0.0
        return {
            "frames_processed": self.state.frame_count,
            "elapsed_seconds": round(elapsed, 2),
            "fps": round(self.state.frame_count / elapsed, 2) if elapsed > 0 else 0.0,
        }

    def _init_output(self):
        os.makedirs(self.output_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.json_file_path = os.path.join(self.output_dir, f"fer_{timestamp}.json")
        self.json_writer = open(self.json_file_path, "w", encoding="utf-8")
        self.json_writer.write("[\n")
        self._json_first_entry = True

    def _close_output(self):
        if self.json_writer:
            self.json_writer.write("\n]\n")
            self.json_writer.close()
            self.json_writer = None
            print(f"[INFO] FER results saved: {self.json_file_path}")

    def _write_json(self, record: dict[str, Any]):
        if not self.json_writer:
            return
        if not self._json_first_entry:
            self.json_writer.write(",\n")
        self.json_writer.write(json.dumps(record, ensure_ascii=False))
        self._json_first_entry = False
