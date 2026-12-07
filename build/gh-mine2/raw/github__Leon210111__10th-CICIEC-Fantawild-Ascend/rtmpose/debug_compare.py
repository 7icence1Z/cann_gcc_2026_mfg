"""Benchmark multi-thread pipeline vs sync AIPP."""
import sys, cv2, numpy as np, time, queue
sys.path.insert(0, '.')
sys.path.insert(0, "/usr/local/Ascend/thirdpart/aarch64")
sys.path.insert(0, "/usr/local/Ascend/thirdpart/aarch64/acllite")
from acllite.acllite_resource import AclLiteResource
import acl

acl_res = AclLiteResource(); acl_res.init()
context = acl_res.context

from src.engines.object_detection.yolox_aipp import YOLOXAipp
from src.engines.pose_estimation.rtmpose_batch_aipp import RTMPoseBatchAipp
from src.engines.pose_estimation.rtmpose import RTMPose
from src.engines.pose_estimation.rtmpose_pipeline import RTMPosePipeline
from src.visualization import draw_skeleton

bgr = cv2.imread('/home/HwHiAiUser/nvme/ai_development/rtmpose/assets/tests/coco/000000197388.jpg')
h, w = bgr.shape[:2]
h, w = h - h % 2, w - w % 2
bgr = bgr[:h, :w]
yuv = cv2.cvtColor(bgr, cv2.COLOR_BGR2YUV_I420)
y = yuv[:h].reshape(-1); u = yuv[h:h+h//4].reshape(h//2,w//2); v = yuv[h+h//4:].reshape(h//2,w//2)
uv_p = np.empty((h//2,w),dtype=np.uint8); uv_p[:,0::2]=u; uv_p[:,1::2]=v
nv12 = np.concatenate([y, uv_p.reshape(-1)])

det = YOLOXAipp('models/om_aipp/yolox-tiny-aipp.om', model_input_size=(416,416), mode='human'); det.init()
pose = RTMPoseBatchAipp('/home/HwHiAiUser/nvme/ai_development/rtmpose/models/om/rtmpose-s-dynamic1248-fp32.om', model_input_size=(192,256)); pose.init()
#pose = RTMPose('/home/HwHiAiUser/nvme/ai_development/rtmpose/models/om/rtmpose_s_256x192_fp32.om',model_input_size=(192,256)); pose.init();

N = 52

# warmup sync
bboxes = det.call_nv12(nv12, (h,w))
_pose_call = (lambda bb: pose.call_nv12(nv12, (h,w), bboxes=list(bb))) if hasattr(pose, '_stream') else (lambda bb: pose(bgr, bboxes=list(bb)))
for _ in range(5): _pose_call(bboxes)

# --- sync baseline ---
det_ms_acc, pose_ms_acc = 0.0, 0.0
t0 = time.perf_counter()
for _ in range(N):
    t1 = time.perf_counter()
    bb = det.call_nv12(nv12, (h,w))
    det_ms_acc += time.perf_counter() - t1
    t1 = time.perf_counter()
    kpts_s, sc_s = _pose_call(bb)
    pose_ms_acc += time.perf_counter() - t1
sync_ms = (time.perf_counter()-t0)/N*1000
print(f'  det: {det_ms_acc/N*1000:.1f} ms/frame  pose: {pose_ms_acc/N*1000:.1f} ms/frame  n_persons={len(bb)}')

# --- pipelined (create AFTER sync benchmark to avoid shared state) ---
pipeline = RTMPosePipeline(pose, context)

# --- pipelined ---
results = []
pending = False
t0 = time.perf_counter()
for i in range(N):
    bb = det.call_nv12(nv12, (h,w))   # det on main thread
    pipeline.submit(nv12, (h,w), list(bb))  # preprocess + NPU submit in InferThread
    if pending:
        kpts_p, sc_p = pipeline.get_result()
        results.append((kpts_p, sc_p))
    else:
        pending = True
# flush last
kpts_p, sc_p = pipeline.get_result()
results.append((kpts_p, sc_p))
pipe_ms = (time.perf_counter()-t0)/N*1000

print(f'E2E sync:      {sync_ms:.1f} ms/frame')
print(f'E2E pipelined: {pipe_ms:.1f} ms/frame')
print(f'Speedup: {sync_ms/pipe_ms:.2f}x')

kpts_p, sc_p = results[-1]
diffs = np.linalg.norm(kpts_s - kpts_p, axis=-1)
print(f'kpts diff sync vs pipeline: mean={diffs.mean():.2f} max={diffs.max():.2f}')

vis = draw_skeleton(bgr.copy(), kpts_p, sc_p, kpt_thr=0.3)
cv2.imwrite('outputs/compare_aipp.jpg', vis)

pipeline.release(); det.release(); pose.release(); del acl_res
