"""Task 5: Process video without YOLOX detection, push axis-angle to Redis.

Usage:
  python redis/video_direct_spin_producer.py                  # full frame
  python redis/video_direct_spin_producer.py --bbox center    # center 80% crop
  python redis/video_direct_spin_producer.py --bbox 100,50,500,600  # manual x1,y1,x2,y2
"""

import sys
import os
import json
import argparse
import cv2
import numpy as np

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)

sys.path.insert(0, '/usr/local/Ascend/thirdpart/aarch64')
sys.path.insert(0, '/usr/local/Ascend/thirdpart/aarch64/acllite')
sys.path.insert(0, os.path.join(_ROOT, 'src'))

import importlib.util as _ilu
_spec = _ilu.spec_from_file_location("redis_client", os.path.join(_HERE, "redis_client.py"))
_mod = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
RedisClient = _mod.RedisClient

from smooth_moving_avg import BoneSmoother
from acllite.acllite_resource import AclLiteResource
from direct_spin_pipeline import DirectSpinPipeline

SPIN_MODEL       = os.path.join(_ROOT, 'models', 'spin_full.om')
VIDEO_PATH       = os.path.join(_ROOT, 'video', 'kunkun.mp4')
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


def build_packet(spin_result, img_w, img_h):
    bone_axis = [spin_result['global_orient'][0]] + spin_result['body_pose']
    root_position = compute_root_position(
        spin_result['pred_cam'], spin_result['bbox'], img_w, img_h)
    return {'bone_axis': bone_axis, 'root_position': root_position}


def resolve_bbox(mode, img_w, img_h):
    if mode == 'full' or mode is None:
        return np.array([0, 0, img_w, img_h], dtype=np.float32)
    if mode == 'center':
        mx, my = img_w * 0.1, img_h * 0.1
        return np.array([mx, my, img_w - mx, img_h - my], dtype=np.float32)
    # manual: "x1,y1,x2,y2"
    return np.array([float(v) for v in mode.split(',')], dtype=np.float32)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--bbox', default='full',
                        help='full | center | x1,y1,x2,y2')
    args = parser.parse_args()

    acl_resource = AclLiteResource()
    acl_resource.init()

    pipeline      = DirectSpinPipeline(SPIN_MODEL)
    client        = RedisClient(REDIS_HOST, REDIS_PORT)
    client.start()
    smoother      = BoneSmoother()
    root_smoother = RootPositionSmoother(alpha=0.4)

    cap = cv2.VideoCapture(VIDEO_PATH)
    if not cap.isOpened():
        raise RuntimeError(f'Cannot open video: {VIDEO_PATH}')
    img_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    img_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    bbox  = resolve_bbox(args.bbox, img_w, img_h)

    frame_idx = 0
    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                break

            result = json.loads(pipeline(frame, bbox))
            packet = build_packet(result, img_w, img_h)
            packet['bone_axis']     = smoother.smooth(packet['bone_axis'])
            packet['root_position'] = root_smoother.smooth(packet['root_position'])
            client.store(REDIS_QUEUE_NAME, json.dumps(packet))
            print(f'Frame {frame_idx}: pushed')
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
