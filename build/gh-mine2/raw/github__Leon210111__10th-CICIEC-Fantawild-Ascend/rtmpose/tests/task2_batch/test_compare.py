import sys, cv2, numpy as np
sys.path.insert(0, '.')
from src.engines.object_detection.rtmdet import RTMDet  # triggers acllite path injection
from acllite.acllite_resource import AclLiteResource
acl_resource = AclLiteResource(); acl_resource.init()

from src.engines.object_detection.rtmdet import RTMDet
from src.engines.pose_estimation.rtmpose import RTMPose
from src.engines.pose_estimation.rtmpose_batch import RTMPoseBatch

img = cv2.imread('assets/tests/coco/000000197388.jpg')
det = RTMDet('models/om/rtmdet-n-person.om', model_input_size=(320,320), score_thr=0.25)
det.init()
bboxes = det(img)
print('bboxes:', len(bboxes))

p1 = RTMPose('models/om/rtmpose-s-fp32_x86.om', model_input_size=(192,256))
p1.init()
k1, s1 = p1(img, bboxes[:1])
print('Static  kpt[0,0:3]:', k1[0,:3])
print('Static  score[0,0:3]:', s1[0,:3])

p2 = RTMPoseBatch('models/om/rtmpose-s-dynamic1248.om', model_input_size=(192,256))
p2.init()
k2, s2 = p2(img, bboxes[:1])
print('Batch   kpt[0,0:3]:', k2[0,:3])
print('Batch   score[0,0:3]:', s2[0,:3])

p1.release(); p2.release(); det.release()
del acl_resource
