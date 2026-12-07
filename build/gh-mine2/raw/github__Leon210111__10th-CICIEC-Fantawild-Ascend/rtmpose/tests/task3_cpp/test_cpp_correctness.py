"""Verify RTMPoseBatchCpp correctness vs RTMPoseBatch."""
import sys, cv2, numpy as np
sys.path.insert(0, '.')
from src.engines.object_detection.yolox import YOLOX
from src.engines.pose_estimation.rtmpose_batch import RTMPoseBatch
from src.engines.pose_estimation.rtmpose_batch_cpp import RTMPoseBatchCpp
from acllite.acllite_resource import AclLiteResource

acl_resource = AclLiteResource(); acl_resource.init()

MODEL = 'models/om/rtmpose-s-dynamic1248-fp32.om'
img = cv2.imread('assets/tests/coco/000000197388.jpg')

det = YOLOX('models/om/yolox_tiny_416x416.om', model_input_size=(416,416), score_thr=0.4)
det.init()
bboxes = det(img)
print(f"bboxes: {len(bboxes)}")

p1 = RTMPoseBatch(MODEL, model_input_size=(192,256)); p1.init()
k1, s1 = p1(img, bboxes)

p2 = RTMPoseBatchCpp(MODEL, model_input_size=(192,256)); p2.init()
k2, s2 = p2(img, bboxes)

print(f"\n{'Person':<8} {'Py kpt[0]':<25} {'C++ kpt[0]':<25} {'diff'}")
for i in range(len(bboxes)):
    py  = f"({k1[i,0,0]:.1f},{k1[i,0,1]:.1f})"
    cpp = f"({k2[i,0,0]:.1f},{k2[i,0,1]:.1f})"
    d   = np.linalg.norm(k1[i] - k2[i])
    print(f"{i:<8} {py:<25} {cpp:<25} {d:.2f}px")

print(f"\nMax keypoint diff: {np.max(np.linalg.norm(k1-k2, axis=-1)):.2f}px")
p1.release(); p2.release(); det.release(); del acl_resource
