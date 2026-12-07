"""RTMpose Local Inference Server

本地推理模式（--mode local）：
  直接从本地摄像头或视频文件读取帧，在本设备执行推理，可选显示/保存结果。
  无需网络连接，无需 aiortc。
"""

import os
import time
from datetime import datetime
from typing import Optional, Union

import cv2
import numpy as np

from .base import RTMPoseServerBase


class RTMPoseLocalServer(RTMPoseServerBase):
    """本地推理服务器

    适用于本地推理模式（--mode local）：
      本设备摄像头/视频文件 → 直接推理 → 可选显示窗口 / 保存视频+JSON
    """

    def __init__(
        self,
        source: Union[int, str] = 0,
        det_model_path: Optional[str] = None,
        pose_model_path: Optional[str] = None,
        conf_thresh: float = 0.20,
        output_dir: str = "outputs/local",
        save_video: bool = False,
        show_window: bool = False,
        max_frames: Optional[int] = None,
    ):
        """
        Args:
            source:      摄像头设备 ID（int）或视频��件路径（str）
            model_path:  RTMO .om 模型路径
            conf_thresh: 检测置信度阈值
            output_dir:  输出目录（JSON + 视频）
            save_video:  是否��存带骨架的视频
            show_window: 是否打开 OpenCV 预览窗口（需要显示环境）
            max_frames:  最多处理帧数，None 表示不限制
        """
        super().__init__(det_model_path, pose_model_path, conf_thresh, output_dir, save_video)
        self.source = source
        self.show_window = show_window
        self.max_frames = max_frames
        self._cap: Optional[cv2.VideoCapture] = None

    # ------------------------------------------------------------------
    # Capture lifecycle
    # ------------------------------------------------------------------

    def _open_capture(self) -> bool:
        self._cap = cv2.VideoCapture(self.source)
        if not self._cap.isOpened():
            print(f"[ERROR] Cannot open source: {self.source}")
            return False
        fps = self._cap.get(cv2.CAP_PROP_FPS) or 30.0
        w   = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h   = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        print(f"[INFO] Source opened: {self.source} ({w}x{h} @ {fps:.1f}fps)")
        if self.save_video:
            self.visualizer.fps = fps
        return True

    def _close_capture(self):
        if self._cap:
            self._cap.release()
            self._cap = None

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------

    def run(self):
        print("=" * 60)
        print("RTMpose Local Inference Server")
        print("=" * 60)
        print(f"[INFO] Source:     {self.source}")
        print(f"[INFO] Det Model:  {self.det_model_path}")
        print(f"[INFO] Pose Model: {self.pose_model_path}")
        print(f"[INFO] Output dir: {self.output_dir}")
        print(f"[INFO] Save video: {self.save_video}")
        print(f"[INFO] Show window:{self.show_window}")
        if self.max_frames:
            print(f"[INFO] Max frames: {self.max_frames}")
        print("[INFO] Press Ctrl+C (or 'q' in window) to stop\n")

        self.init_engine()
        if not self._open_capture():
            self.release_engine()
            return

        self.init_output()
        self.is_running = True
        self.is_processing = True
        self.frame_count = 0
        self.start_time = time.time()

        try:
            while self.is_running:
                ret, frame = self._cap.read()
                if not ret or frame is None:
                    print("[INFO] End of stream")
                    break

                keypoints, scores, kp_data = self.run_inference(frame)

                record = {
                    "type": "keypoints",
                    "frame_id": self.frame_count,
                    **kp_data,
                }
                self._write_json(record)

                if self.save_video and self.visualizer:
                    vis = self.visualizer.draw_pose(frame, keypoints, scores)
                    if self._video_writer is None:
                        self._init_video_writer(vis)
                    if self._video_writer:
                        self._video_writer.write(vis)

                if self.show_window:
                    display = frame.copy()
                    if self.visualizer:
                        display = self.visualizer.draw_pose(frame, keypoints, scores)
                    cv2.imshow("RTMpose Local", display)
                    if cv2.waitKey(1) & 0xFF == ord("q"):
                        print("[INFO] Quit key pressed")
                        break

                self.frame_count += 1
                if self.frame_count % 30 == 0:
                    stats = self._get_stats()
                    print(f"[INFO] Frame {self.frame_count}, FPS: {stats['fps']}")

                if self.max_frames and self.frame_count >= self.max_frames:
                    print(f"[INFO] Reached max_frames={self.max_frames}")
                    break

        except KeyboardInterrupt:
            print("\n[INFO] Interrupted by user")
        finally:
            stats = self._get_stats()
            print(f"\n[INFO] Done. Processed {stats['frames_processed']} frames "
                  f"at {stats['fps']} fps")
            self._close_capture()
            self.close_output()
            if self.show_window:
                cv2.destroyAllWindows()
            self.release_engine()

    def stop(self):
        self.is_running = False
