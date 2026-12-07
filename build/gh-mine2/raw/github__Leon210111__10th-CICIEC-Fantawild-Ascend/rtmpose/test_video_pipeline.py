"""Test pipeline on h264 video, write visualized output."""
import sys, cv2, numpy as np, time
sys.path.insert(0, '.')
sys.path.insert(0, "/usr/local/Ascend/thirdpart/aarch64")
sys.path.insert(0, "/usr/local/Ascend/thirdpart/aarch64/acllite")
from acllite.acllite_resource import AclLiteResource
import acl

acl_res = AclLiteResource(); acl_res.init()
context = acl_res.context

from src.engines.object_detection.yolox_aipp import YOLOXAipp
from src.engines.pose_estimation.rtmpose_batch_aipp import RTMPoseBatchAipp
from src.engines.pose_estimation.rtmpose_pipeline import RTMPosePipeline
from src.visualization import draw_skeleton

VIDEO = '/home/HwHiAiUser/nvme/ai_development/RTMpose/assets/h264/test1_640x640.h264'
OUT   = 'outputs/test_video_pipeline.mp4'

det  = YOLOXAipp('models/om_aipp/yolox-tiny-aipp.om', model_input_size=(416,416), mode='human'); det.init()
pose = RTMPoseBatchAipp('models/om_aipp/rtmpose-s-fp32-aipp-dymaic1248.om', model_input_size=(192,256)); pose.init()
pipeline = RTMPosePipeline(pose, context)

cap = cv2.VideoCapture(VIDEO)
fps = cap.get(cv2.CAP_PROP_FPS) or 25
w   = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
h   = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
out = cv2.VideoWriter(OUT, cv2.VideoWriter_fourcc(*'mp4v'), fps, (w, h))

def bgr_to_nv12(bgr):
    h, w = bgr.shape[:2]
    yuv = cv2.cvtColor(bgr, cv2.COLOR_BGR2YUV_I420)
    u = yuv[h:h+h//4].reshape(h//2, w//2)
    v = yuv[h+h//4:].reshape(h//2, w//2)
    uv = np.empty((h//2, w), dtype=np.uint8); uv[:,0::2]=u; uv[:,1::2]=v
    return np.concatenate([yuv[:h].reshape(-1), uv.reshape(-1)])

frames, pending_bgr, t0 = [], False, time.perf_counter()
n = 0
while True:
    ret, bgr = cap.read()
    if not ret:
        break
    h2, w2 = bgr.shape[:2]
    h2, w2 = h2 - h2%2, w2 - w2%2
    bgr = bgr[:h2, :w2]
    nv12 = bgr_to_nv12(bgr)
    bb = det.call_nv12(nv12, (h2, w2))
    pipeline.submit(nv12, (h2, w2), list(bb))
    if pending_bgr is not False:
        kpts, sc = pipeline.get_result()
        vis = draw_skeleton(pending_bgr.copy(), kpts, sc, kpt_thr=0.3)
        out.write(vis)
    pending_bgr = bgr
    n += 1

# flush last frame
if pending_bgr is not False:
    kpts, sc = pipeline.get_result()
    vis = draw_skeleton(pending_bgr.copy(), kpts, sc, kpt_thr=0.3)
    out.write(vis)

elapsed = time.perf_counter() - t0
print(f'{n} frames  {elapsed*1000/n:.1f} ms/frame  -> {OUT}')

cap.release(); out.release()
pipeline.release(); det.release(); pose.release(); del acl_res
