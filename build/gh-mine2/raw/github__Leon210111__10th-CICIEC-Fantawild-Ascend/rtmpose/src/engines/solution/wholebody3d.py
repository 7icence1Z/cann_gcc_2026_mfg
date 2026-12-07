# import numpy as np

from ..object_detection import YOLOX
from ..object_detection.yolox_aipp import YOLOXAipp
from ..pose_estimation import RTMO, RTMPose3d
from ..pose_estimation.rtmpose_aipp import RTMPoseAipp
import numpy as np

class WholeBody3d:
    """Body pose estimation pipeline.

    Equivalent to rtmlib's Body class but for Ascend NPU.
    Supports both two-stage (detector + pose) and single-stage (RTMO) pipelines.
    """

    def __init__(self,
                 det: str = None,
                 det_input_size: tuple = (640, 640),
                 pose: str = None,
                 aipp_mode = False,
                 pose_input_size: tuple = (288, 384),
                 to_openpose: bool = False,
                 backend: str = 'ascend',
                 device: str = 'npu'):
        """
        Initialize Body pose estimation pipeline.

        Args:
            det: Path to detection model (.om file). If None, uses full-image pose estimation.
            det_input_size: Detection model input size (W, H)
            pose: Path to pose model (.om file)
            pose_input_size: Pose model input size (W, H)
            to_openpose: Whether to convert keypoints to OpenPose format
            backend: Backend type (always 'ascend')
            device: Device type (always 'npu')
        """
        # Check if single-stage RTMO model
        if pose is not None and 'rtmo' in pose.lower():
            # Single-stage RTMO pipeline
            self.one_stage = True
            self.det_model = None
            self.pose_model = RTMO(pose,
                                   model_input_size=pose_input_size,
                                   to_openpose=to_openpose,
                                   backend=backend,
                                   device=device)
            self.pose_model.init()
        else:
            # Two-stage pipeline: detector + pose estimator
            self.one_stage = False

            if det is not None:
                self.det_model = YOLOX(det,
                                         model_input_size=det_input_size,
                                         backend=backend,
                                         mode='human',
                                         aipp_mode=aipp_mode)
                self.det_model.init()
            else:
                raise  ValueError("Det model missing.")
            if pose is not None:
                self.pose_model = RTMPose3d(pose,
                                        model_input_size=pose_input_size,
                                        to_openpose=to_openpose,
                                        backend=backend,
                                        aipp_mode=aipp_mode,
                                        device=device)
                self.pose_model.init()
            else:
                raise ValueError("Pose model missing.")

    # def __call__(self, image: np.ndarray):
    #     """Run pose estimation on image.

    #     Args:
    #         image: BGR image (H, W, 3) or YUV420SP_U8,  image

    #     Returns:
    #         tuple: (keypoints, scores)
    #             - keypoints: np.ndarray of shape (N, K, 2)
    #             - scores: np.ndarray of shape (N, K)
    #     """
    #     if self.one_stage:
    #         # Single-stage RTMO
    #         keypoints, scores = self.pose_model(image)
    #     else:
    #         # Two-stage: detect persons first
    #         if self.det_model is not None:
    #             bboxes = self.det_model(image)
    #             keypoints, scores = self.pose_model(image, bboxes=bboxes)
    #         else:
    #             # Single person mode: use full image
    #             keypoints, scores = self.pose_model(image)

    #     return keypoints, scores
    def __call__(self, image: np.ndarray):
        bboxes = self.det_model(image)
        keypoints, scores, keypoints_simcc, keypoints_2d = self.pose_model(image, bboxes=bboxes)

        return keypoints, scores, keypoints_simcc, keypoints_2d
    # def call_yuv420p(self, y: np.ndarray, u: np.ndarray, v: np.ndarray, shape: tuple):
    #     """YUV420p direct path for AIPP models."""
    #     if self.one_stage:
    #         return self.pose_model.call_yuv420p(y, u, v, shape)
    #     bboxes = self.det_model.call_yuv420p(y, u, v, shape) if self.det_model is not None else []
    #     return self.pose_model.call_yuv420p(y, u, v, shape, bboxes=bboxes)

    def release(self):
        """Release model resources."""
        if self.det_model is not None:
            self.det_model.release()
        self.pose_model.release()