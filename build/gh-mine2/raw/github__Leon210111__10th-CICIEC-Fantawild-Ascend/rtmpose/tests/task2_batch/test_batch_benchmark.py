"""Benchmark: static single-inference vs dynamic batch pose inference."""
import sys, os, time, cv2, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.engines.pose_estimation.rtmpose import RTMPose
from src.engines.pose_estimation.rtmpose_batch import RTMPoseBatch
from src.engines.object_detection.rtmdet import RTMDet
from acllite.acllite_resource import AclLiteResource

acl_resource = AclLiteResource()
acl_resource.init()

DET_MODEL     = 'models/om/rtmdet-n-person.om'
STATIC_MODEL  = 'models/om/rtmpose-s-fp32_x86.om'
DYNAMIC_MODEL = 'models/om/rtmpose-s-dynamic1248.om'
IMG_PATH = '/home/HwHiAiUser/nvme/ai_development/rtmpose/assets/tests/coco/000000197388.jpg'
N = 20

img = cv2.imread(IMG_PATH)
det = RTMDet(DET_MODEL, model_input_size=(320, 320), score_thr=0.25)
det.init()
bboxes = det(img)
print(f"Detected {len(bboxes)} person(s)\n")

# --- Static model ---
pose_static = RTMPose(STATIC_MODEL, model_input_size=(192, 256))
pose_static.init()
pose_static(img, bboxes)  # warmup

# NPU only
imgs_pre = [pose_static.preprocess(img, b) for b in bboxes]
pose_static.infer([imgs_pre[0][0]])
t0 = time.time()
for _ in range(N):
    for inp, _, _ in imgs_pre:
        pose_static.infer([inp])
t_static_npu = (time.time() - t0) / N * 1000

# end-to-end
t0 = time.time()
for _ in range(N):
    pose_static(img, bboxes)
t_static_e2e = (time.time() - t0) / N * 1000
print(f"[Static  serial]  NPU={t_static_npu:.1f}ms  E2E={t_static_e2e:.1f}ms  preprocess={t_static_e2e-t_static_npu:.1f}ms")
pose_static.release()

# --- Dynamic batch model ---
pose_dyn = RTMPoseBatch(DYNAMIC_MODEL, model_input_size=(192, 256))
pose_dyn.init()
pose_dyn(img, bboxes)  # warmup

# NPU only
batch = next(b for b in (1, 2, 4, 8) if b >= len(bboxes))
inp_batch = np.concatenate([i[0] for i in imgs_pre], axis=0)
if batch > len(bboxes):
    pad = np.zeros((batch - len(bboxes), *inp_batch.shape[1:]), dtype=np.float32)
    inp_batch = np.concatenate([inp_batch, pad], axis=0)
pose_dyn.model._execute_with_dynamic_batch_size([inp_batch], batch)
t0 = time.time()
for _ in range(N):
    pose_dyn.model._execute_with_dynamic_batch_size([inp_batch], batch)
t_dyn_npu = (time.time() - t0) / N * 1000

# end-to-end
t0 = time.time()
for _ in range(N):
    pose_dyn(img, bboxes)
t_dyn_e2e = (time.time() - t0) / N * 1000
print(f"[Dynamic batch={batch}] NPU={t_dyn_npu:.1f}ms  E2E={t_dyn_e2e:.1f}ms  preprocess={t_dyn_e2e-t_dyn_npu:.1f}ms")

print(f"\nNPU speedup: {t_static_npu/t_dyn_npu:.2f}x  |  E2E speedup: {t_static_e2e/t_dyn_e2e:.2f}x")
pose_dyn.release()
det.release()
del acl_resource
