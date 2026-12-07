"""Debug person[0] preprocess difference."""
import sys, cv2, numpy as np
sys.path.insert(0, '.')
from src.engines.pose_estimation.pre_processings import bbox_xyxy2cs, top_down_affine
from src.cpp.preprocess_wrapper import PreprocessBuffer
from acllite.acllite_resource import AclLiteResource

r = AclLiteResource(); r.init()
img = cv2.imread('assets/tests/coco/000000197388.jpg')
bbox = np.array([369.6154, 159.13463, 637.30774, 389.23077])

# Python
center, scale = bbox_xyxy2cs(bbox, padding=1.25)
resized, scale2 = top_down_affine((192, 256), scale, center, img)
print(f"Python center={center} scale={scale2}")
print(f"Python resized[0,0]={resized[0,0]}")

# C++
buf = PreprocessBuffer(1, 192, 256, [123.675,116.28,103.53], [58.395,57.12,57.375])
_, centers, scales = buf(img, [bbox])
print(f"C++    center={centers[0]} scale={scales[0]}")

del r
