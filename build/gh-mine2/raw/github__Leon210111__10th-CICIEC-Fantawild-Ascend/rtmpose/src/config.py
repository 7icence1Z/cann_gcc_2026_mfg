from __future__ import annotations
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DET_MODEL_PATH = os.path.join(PROJECT_ROOT, "models/om/yolox_tiny_416x416.om")
POSE_MODEL_PATH = os.path.join(PROJECT_ROOT, "models/om/rtmpose3d_x_384x288.om")
MODEL_TYPE = "wholebody3d"

# AIPP fast path models (NV12 input, on-chip CSC+normalize)
DET_MODEL_PATH_AIPP  = os.path.join(PROJECT_ROOT, "models/om_aipp/yolox-tiny-aipp.om")
POSE_MODEL_PATH_AIPP = os.path.join(PROJECT_ROOT, "models/om_aipp/rtmpose-s-fp32-aipp-dymaic1248.om")

DET_INPUT_SIZE = (416, 416)
# (W,H) 须与 Pose AIPP .om 的输入分辨率一致。
# OM 报错 Input 589824 vs 1327104 时：1327104/8=165888=384×288 NV12，
# 说明当前 .om 为 384×288，不能仍用 (192,256)。
POSE_INPUT_SIZE = (384, 288)
SCORE_THR = 0.3
NMS_THR = 0.3
KPT_THR = 0.4

OUTPUT_DIR = os.path.join(PROJECT_ROOT, "outputs/live")

WS_HOST = "0.0.0.0"
WS_PORT = 8766
HTTP_HOST = "0.0.0.0"
HTTP_PORT = 8081
WS_H264_PORT = 8767
