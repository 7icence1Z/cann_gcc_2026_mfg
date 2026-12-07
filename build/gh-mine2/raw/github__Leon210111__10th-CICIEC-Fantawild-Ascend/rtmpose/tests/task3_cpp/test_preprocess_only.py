import sys, cv2, numpy as np, time
sys.path.insert(0, '.')
from src.engines.object_detection.rtmdet import RTMDet
from src.engines.pose_estimation.rtmpose import RTMPose
from src.cpp.preprocess_wrapper import preprocess_batch
from acllite.acllite_resource import AclLiteResource

r = AclLiteResource(); r.init()
det = RTMDet('models/om/rtmdet-n-person.om', model_input_size=(320,320), score_thr=0.25)
det.init()
img = cv2.imread('assets/tests/coco/000000197388.jpg')
bboxes = det(img)
p = RTMPose('models/om/rtmpose-s-fp32_x86.om', model_input_size=(192,256))
p.init()

N = 100
mean = [123.675, 116.28, 103.53]
std  = [58.395, 57.12, 57.375]

t0 = time.time()
for _ in range(N):
    for b in bboxes:
        p.preprocess(img, b)
print(f'Python preprocess: {(time.time()-t0)/N*1000:.2f}ms ({len(bboxes)} persons)')

t0 = time.time()
for _ in range(N):
    preprocess_batch(img, bboxes, 192, 256, mean, std)
print(f'C++    preprocess: {(time.time()-t0)/N*1000:.2f}ms ({len(bboxes)} persons)')

del r
