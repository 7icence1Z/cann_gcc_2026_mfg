import sys, cv2, numpy as np
sys.path.insert(0, '.')
from src.engines.object_detection.yolox import YOLOX
from acllite.acllite_resource import AclLiteResource
acl_resource = AclLiteResource(); acl_resource.init()

from src.engines.pose_estimation.rtmpose import RTMPose
from src.engines.pose_estimation.rtmpose_batch import RTMPoseBatch

img = cv2.imread('assets/tests/coco/000000197388.jpg')
det = YOLOX('models/om/yolox_tiny_416x416.om', model_input_size=(416,416), score_thr=0.4)
det.init()
bboxes = det(img)
print(f"bboxes: {len(bboxes)}")
for i,b in enumerate(bboxes): print(f"  bbox[{i}]: {b}")

p1 = RTMPose('models/om/rtmpose-s-fp32_x86.om', model_input_size=(192,256)); p1.init()
print("\n=== Static RTMPose ===")
for i,bbox in enumerate(bboxes):
    inp, c, s = p1.preprocess(img, bbox)
    out = p1.infer([inp])
    kpts, sc = p1.postprocess(out, c, s)
    print(f"  person[{i}]: center={c} kpt[0]={kpts[0,0,0]:.1f},{kpts[0,0,1]:.1f}")

p2 = RTMPoseBatch('/home/HwHiAiUser/nvme/ai_development/rtmpose/models/om/rtmpose-s-dynamic1248-fp32.om', model_input_size=(192,256)); p2.init()
print("\n=== RTMPoseBatch ===")
kpts_all, sc_all = p2(img, bboxes)
for i in range(len(bboxes)):
    print(f"  person[{i}]: kpt[0]={kpts_all[i,0,0]:.1f},{kpts_all[i,0,1]:.1f}")

p1.release(); p2.release(); det.release(); del acl_resource
