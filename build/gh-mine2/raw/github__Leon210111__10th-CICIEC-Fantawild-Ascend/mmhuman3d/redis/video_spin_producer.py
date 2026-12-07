"""Task 2: Process video/kunkun.mp4 with SPIN, push axis-angle per frame to Redis.

Joint order (24): pelvis(global_orient), left_hip, right_hip, spine1,
left_knee, right_knee, spine2, left_ankle, right_ankle, spine3,
left_foot, right_foot, neck, left_collar, right_collar, head,
left_shoulder, right_shoulder, left_elbow, right_elbow,
left_wrist, right_wrist, left_hand, right_hand
"""

# 只需替换 import 行，其余代码不变：

#  # 当前（EMA）
#  from smoother import BoneSmoother
#
#  # 替换为以下任意一行：
#  from smooth_kalman import BoneSmoother
#  from smooth_moving_avg import BoneSmoother
#  from smooth_one_euro import BoneSmoother
#  from smooth_lowpass_iir import BoneSmoother
#  from smooth_slerp import BoneSmoother

#  #实例化时各算法的关键参数：

#  BoneSmoother(alpha=0.4)           # smoother / smooth_slerp
#  BoneSmoother(window=5)            # smooth_moving_avg
#  BoneSmoother(q_noise=1e-3, r_noise=1e-1)  # smooth_kalman
#  BoneSmoother(min_cutoff=1.0, beta=0.1, fps=30.0)  # smooth_one_euro
#  BoneSmoother(cutoff_hz=5.0, fps=30.0)     # smooth_lowpass_iir

import sys
import os
import json
import cv2
import numpy as np

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)

sys.path.insert(0, '/usr/local/Ascend/thirdpart/aarch64')
sys.path.insert(0, '/usr/local/Ascend/thirdpart/aarch64/acllite')
sys.path.insert(0, os.path.join(_ROOT, 'src'))
# Import redis_client via importlib to avoid shadowing the redis package
import importlib.util as _ilu
_spec = _ilu.spec_from_file_location("redis_client", os.path.join(_HERE, "redis_client.py"))
_mod = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
RedisClient = _mod.RedisClient

# from smoother import BoneSmoother
# from smooth_kalman import BoneSmoother        # too slow
from smooth_moving_avg import BoneSmoother      
# from smooth_one_euro import BoneSmoother      # a little slow
# from smooth_lowpass_iir import BoneSmoother   # strange
# from smooth_slerp import BoneSmoother         # strange

from acllite.acllite_resource import AclLiteResource
from spin_pipeline import SpinPipeline

DET_MODEL  = os.path.join(_ROOT, 'models', 'yolox_tiny_416x416.om')
SPIN_MODEL = os.path.join(_ROOT, 'models', 'spin_full.om')
VIDEO_PATH = os.path.join(_ROOT, 'video', 'kunkun.mp4')

REDIS_HOST       = '127.0.0.1'
REDIS_PORT       = 6379
REDIS_QUEUE_NAME = 'SPIN_TCP:BoneAxis'


def compute_root_position(pred_cam, bbox, img_w, img_h,
                          focal=5000.0, img_size=224.0):
    s, tx_cam, ty_cam = pred_cam
    x1, y1, x2, y2 = bbox
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    tz = 2 * focal / (img_size * s)
    tx = tx_cam + (2 * cx - img_w) / img_w / s
    ty = ty_cam + (2 * cy - img_h) / img_h / s
    return [tx, ty, tz]


class RootPositionSmoother:
    def __init__(self, alpha=0.4):
        self._alpha = alpha
        self._prev = None

    def smooth(self, pos):
        if self._prev is None:
            self._prev = pos[:]
        else:
            a = self._alpha
            self._prev = [a*p + (1-a)*q for p, q in zip(pos, self._prev)]
        return self._prev[:]


def build_packet(spin_result: dict, img_w: int, img_h: int) -> str:
    global_orient = spin_result['global_orient']
    body_pose     = spin_result['body_pose']
    bone_axis = [global_orient[0]] + body_pose
    root_position = compute_root_position(
        spin_result['pred_cam'], spin_result['bbox'], img_w, img_h)
    return json.dumps({'bone_axis': bone_axis, 'root_position': root_position})


_acl_resource = None

def main():
    global _acl_resource
    _acl_resource = AclLiteResource()
    _acl_resource.init()

    pipeline = SpinPipeline(DET_MODEL, SPIN_MODEL)
    client   = RedisClient(REDIS_HOST, REDIS_PORT)
    client.start()
    smoother = BoneSmoother()
    root_smoother = RootPositionSmoother(alpha=0.4)

    cap = cv2.VideoCapture(VIDEO_PATH)
    if not cap.isOpened():
        raise RuntimeError(f'Cannot open video: {VIDEO_PATH}')
    img_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    img_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    frame_idx = 0
    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                break

            result_json = pipeline(frame)
            result = json.loads(result_json)

            if 'error' in result:
                print(f'Frame {frame_idx}: {result["error"]}')
            else:
                packet_dict = json.loads(build_packet(result, img_w, img_h))
                packet_dict['bone_axis'] = smoother.smooth(packet_dict['bone_axis'])
                packet_dict['root_position'] = root_smoother.smooth(packet_dict['root_position'])
                client.store(REDIS_QUEUE_NAME, json.dumps(packet_dict))
                print(f'Frame {frame_idx}: pushed to {REDIS_QUEUE_NAME}')

            frame_idx += 1

    except KeyboardInterrupt:
        print('\nStopped.')
    finally:
        cap.release()
        pipeline.release()
        client.close()
        print(f'Done. Processed {frame_idx} frames.')


if __name__ == '__main__':
    main()
