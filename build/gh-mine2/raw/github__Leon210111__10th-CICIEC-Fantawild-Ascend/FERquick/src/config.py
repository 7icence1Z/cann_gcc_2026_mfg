"""FERquick configuration."""

from __future__ import annotations

import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# The default RetinaFace OM is compiled without AIPP, so preprocessing is done
# in Python as: YUV420P -> BGR -> mean subtraction -> NCHW.
FACE_MODEL_PATH = os.path.join(PROJECT_ROOT, "models/om/retinaface_test_no_aipp.om")
# FACE_MODEL_PATH = os.path.join(PROJECT_ROOT, "models/om/retinaface_640x608_aipp.om")
FACE_MODEL_USES_AIPP = False

# ENet expects RGB inputs. The default OM relies on AIPP to convert DVPP NV12
# crops into RGB and apply ImageNet normalization.
EMOTION_MODEL_PATH = os.path.join(PROJECT_ROOT, "models/om/emotion_enet_b0_224x224_va_mtl.om")
EMOTION_MODEL_USES_AIPP = True

#FACE_ONNX_PATH = os.path.join(PROJECT_ROOT, "models/onnx/RetinaFace_int.onnx")
#EMOTION_ONNX_PATH = os.path.join(PROJECT_ROOT, "models/onnx/enet_b0_8_best_afew.onnx")

OUTPUT_DIR = os.path.join(PROJECT_ROOT, "outputs/live")

WS_HOST = "0.0.0.0"
WS_PORT = 8766
HTTP_HOST = "0.0.0.0"
HTTP_PORT = 8081

FACE_INPUT_W = 640
FACE_INPUT_H = 608
EMOTION_INPUT_W = 224
EMOTION_INPUT_H = 224

FACE_CONF_THRESH = 0.65
FACE_NMS_THRESH = 0.40
MAX_FACES_PER_FRAME = 4

RETINAFACE_STEPS = [8, 16, 32]
RETINAFACE_MIN_SIZES = [[16, 32], [64, 128], [256, 512]]
RETINAFACE_VARIANCES = [0.1, 0.2]

EMOTION_LABELS = [
    "anger",
    "contempt",
    "disgust",
    "fear",
    "happiness",
    "neutral",
    "sadness",
    "surprise",
]
