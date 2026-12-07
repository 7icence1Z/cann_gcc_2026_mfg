"""Benchmark: Python preprocess vs C++ preprocess."""
import sys, os, time, cv2, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.engines.object_detection.rtmdet import RTMDet
from src.engines.pose_estimation.rtmpose_batch import RTMPoseBatch
from src.engines.pose_estimation.rtmpose_batch_cpp import RTMPoseBatchCpp
from acllite.acllite_resource import AclLiteResource

acl_resource = AclLiteResource()
acl_resource.init()

DET_MODEL     = 'models/om/rtmdet-n-person.om'
DYNAMIC_MODEL = 'models/om/rtmpose-s-dynamic1248.om'
IMG_PATH = 'assets/tests/coco/000000197388.jpg'
N = 20

img = cv2.imread(IMG_PATH)
det = RTMDet(DET_MODEL, model_input_size=(320, 320), score_thr=0.25)
det.init()
bboxes = det(img)
print(f"Detected {len(bboxes)} person(s)\n")

def bench(pose, label):
    pose(img, bboxes)  # warmup
    t0 = time.time()
    for _ in range(N):
        pose(img, bboxes)
    e2e = (time.time() - t0) / N * 1000
    print(f"[{label}] E2E={e2e:.1f}ms  ({1000/e2e:.1f} FPS)")
    return e2e

p1 = RTMPoseBatch(DYNAMIC_MODEL, model_input_size=(192, 256)); p1.init()
t1 = bench(p1, "Python preprocess")
p1.release()

p2 = RTMPoseBatchCpp(DYNAMIC_MODEL, model_input_size=(192, 256)); p2.init()
t2 = bench(p2, "C++    preprocess")
p2.release()

print(f"\nSpeedup: {t1/t2:.2f}x")
det.release()
del acl_resource
