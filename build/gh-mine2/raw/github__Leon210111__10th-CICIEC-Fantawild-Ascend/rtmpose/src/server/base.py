"""RTMpose Server Base Class

提供推理引擎生命周期、输出文件管理、关键点格式化等公共功能。
所有服务器实现均继承此类。
"""

import os
import json
import time
from datetime import datetime
from typing import Optional

import cv2
import numpy as np

from src.engines import Body
from src.visualization import draw_skeleton
from .adapter import VisualizerAdapter


class RTMPoseServerBase:
    """RTMpose 服务器公共基类"""

    KP_NAMES = [
        "nose", "left_eye", "right_eye", "left_ear", "right_ear",
        "left_shoulder", "right_shoulder", "left_elbow", "right_elbow",
        "left_wrist", "right_wrist", "left_hip", "right_hip",
        "left_knee", "right_knee", "left_ankle", "right_ankle",
    ]

    def __init__(
        self,
        det_model_path: Optional[str] = None,
        pose_model_path: Optional[str] = None,
        conf_thresh: float = 0.20,
        output_dir: str = "outputs/live",
        save_video: bool = False,
    ):
        self.det_model_path = det_model_path
        self.pose_model_path = pose_model_path
        self.conf_thresh = conf_thresh
        self.output_dir = output_dir
        self.save_video = save_video

        self.is_running = False
        self.is_processing = False
        self.body = None
        self.acl_resource = None
        self.visualizer = None

        self.frame_count = 0
        self.start_time: Optional[float] = None

        self.json_writer = None
        self.json_file_path: Optional[str] = None
        self._json_first_entry = True
        self._video_writer = None
        self._video_output_path: Optional[str] = None

    # ------------------------------------------------------------------
    # Engine lifecycle
    # ------------------------------------------------------------------

    def init_engine(self):
        """初始化 ACL 资源和 Body 推理引擎"""
        print("[INFO] Initializing ACL resource...")
        from acllite.acllite_resource import AclLiteResource
        self.acl_resource = AclLiteResource()
        self.acl_resource.init()

        print(f"[INFO] Loading models:")
        print(f"  Detection: {self.det_model_path}")
        print(f"  Pose: {self.pose_model_path}")

        if self.det_model_path and not os.path.exists(self.det_model_path):
            raise FileNotFoundError(f"Detection model not found: {self.det_model_path}")
        if not os.path.exists(self.pose_model_path):
            raise FileNotFoundError(f"Pose model not found: {self.pose_model_path}")

        self.body = Body(
            det=self.det_model_path,
            det_input_size=(640, 640),
            pose=self.pose_model_path,
            pose_input_size=(256, 192),
            to_openpose=False,
            backend='ascend',
            device='npu'
        )
        print("[INFO] Body engine initialized")

        if self.save_video:
            self.visualizer = VisualizerAdapter(output_dir=self.output_dir, fps=30.0)
            print("[INFO] Visualizer initialized")

    def release_engine(self):
        """释放所有硬件资源"""
        if self.body:
            self.body.release()
            self.body = None
        if self.acl_resource:
            del self.acl_resource
            self.acl_resource = None
        if self.visualizer:
            self.visualizer.release()
            self.visualizer = None
        if self._video_writer:
            self._video_writer.release()
            self._video_writer = None
        print("[INFO] Resources released")

    # ------------------------------------------------------------------
    # Output file management
    # ------------------------------------------------------------------

    def init_output(self):
        """打开 JSON 输出文件，准备写入关键点数据"""
        os.makedirs(self.output_dir, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.json_file_path = os.path.join(self.output_dir, f"keypoints_{ts}.json")
        self.json_writer = open(self.json_file_path, "w")
        self.json_writer.write("[\n")
        self._json_first_entry = True
        if self.save_video:
            self._video_output_path = os.path.join(self.output_dir, f"output_{ts}.mp4")

    def close_output(self):
        """关闭 JSON 文件和视频写入器"""
        if self.json_writer:
            self.json_writer.write("\n]\n")
            self.json_writer.close()
            self.json_writer = None
            print(f"[INFO] Keypoints saved: {self.json_file_path}")
        if self._video_writer:
            self._video_writer.release()
            self._video_writer = None
            print(f"[INFO] Video saved: {self._video_output_path}")

    def _write_json(self, data: dict):
        if self.json_writer:
            if not self._json_first_entry:
                self.json_writer.write(",\n")
            self.json_writer.write(json.dumps(data))
            self._json_first_entry = False

    # ------------------------------------------------------------------
    # Stats & formatting
    # ------------------------------------------------------------------

    def _get_stats(self) -> dict:
        elapsed = time.time() - self.start_time if self.start_time else 0
        return {
            "frames_processed": self.frame_count,
            "elapsed_seconds": round(elapsed, 2),
            "fps": round(self.frame_count / elapsed, 2) if elapsed > 0 else 0,
        }

    def _format_keypoints(self, keypoints: np.ndarray, scores: np.ndarray, image_shape: tuple) -> dict:
        """将引擎输出的 keypoints 和 scores 格式化为可序列化的 dict"""
        h, w = image_shape[:2]
        kp_list = []

        if len(keypoints) > 0 and len(scores) > 0:
            # 取第一个人的关键点
            person_kpts = keypoints[0]
            person_scores = scores[0]

            for i, (kp, score) in enumerate(zip(person_kpts, person_scores)):
                kp_list.append({
                    "id": i,
                    "name": self.KP_NAMES[i] if i < len(self.KP_NAMES) else f"kp_{i}",
                    "x": round(float(kp[0]), 2),
                    "y": round(float(kp[1]), 2),
                    "score": round(float(score), 4),
                })

        confidence = float(scores[0].mean()) if len(scores) > 0 else 0.0

        return {
            "keypoints": kp_list,
            "count": len(kp_list),
            "confidence": round(confidence, 4),
            "max_det_score": round(confidence, 4),
            "image_size": {"width": w, "height": h},
        }

    def run_inference(self, frame: np.ndarray):
        """同步执行推理，返回 (keypoints, scores, formatted_kp_data)"""
        keypoints, scores = self.body(frame)
        kp_data = self._format_keypoints(keypoints, scores, frame.shape)
        return keypoints, scores, kp_data

    def _init_video_writer(self, frame: np.ndarray):
        h, w = frame.shape[:2]
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        self._video_writer = cv2.VideoWriter(
            self._video_output_path, fourcc, 30.0, (w, h)
        )
        print(f"[INFO] Video writer initialized: {self._video_output_path}")
