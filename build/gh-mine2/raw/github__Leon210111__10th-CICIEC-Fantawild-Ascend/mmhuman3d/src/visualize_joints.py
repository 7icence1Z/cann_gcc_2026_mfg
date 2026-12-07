"""Visualize SMPL joints on image using SPIN + SMPL pipeline.

Usage:
    python src/visualize_joints.py \
        --image  /path/to/image.jpg \
        --det    /path/to/yolox_tiny_416x416.om \
        --spin   models/spin_full.om \
        --smpl   models/smpl_with_betas.onnx \
        --output output.jpg
"""

import sys
import argparse
import numpy as np
import cv2
import onnxruntime as ort

sys.path.insert(0, '/home/HwHiAiUser/nvme/ai_development/mmhuman3d/src')
sys.path.insert(0, '/home/HwHiAiUser/nvme/ai_development/rtmpose/src')

from spin_pipeline import _preprocess, SPINEngine
from engines.object_detection.yolox import YOLOX

SMPL_24_NAMES = [
    'pelvis', 'left_hip', 'right_hip', 'spine1',
    'left_knee', 'right_knee', 'spine2',
    'left_ankle', 'right_ankle', 'spine3',
    'left_foot', 'right_foot', 'neck',
    'left_collar', 'right_collar', 'head',
    'left_shoulder', 'right_shoulder',
    'left_elbow', 'right_elbow',
    'left_wrist', 'right_wrist',
    'left_hand', 'right_hand',
]

# SMPL skeleton connections (parent -> child)
SKELETON = [
    (0,1),(0,2),(0,3),(1,4),(2,5),(3,6),(4,7),(5,8),(6,9),
    (7,10),(8,11),(9,12),(9,13),(9,14),(12,15),(13,16),(14,17),
    (16,18),(17,19),(18,20),(19,21),(20,22),(21,23),
]


def project_joints(joints3d: np.ndarray, pred_cam: np.ndarray,
                   bbox: np.ndarray, img_w: int, img_h: int) -> np.ndarray:
    """Project 3D SMPL joints to 2D using SPIN weak-perspective camera.

    SPIN pred_cam is defined in the 224x224 crop coordinate system:
        u_ndc = s * X + tx  (range ~[-1, 1])
        v_ndc = s * Y + ty
        u_crop_px = (u_ndc + 1) * 112
        v_crop_px = (v_ndc + 1) * 112
    Then map crop pixels back to original image:
        u_orig = x1 + u_crop_px * (bw / 224)
        v_orig = y1 + v_crop_px * (bh / 224)
    """
    s, tx, ty = pred_cam
    x1, y1, x2, y2 = bbox
    bw, bh = x2 - x1, y2 - y1

    u_ndc = s * joints3d[:, 0] + tx
    v_ndc = s * joints3d[:, 1] + ty

    # _preprocess crops a square region of size max(bw,bh), top-left at (x1,y1)
    sq = max(bw, bh)
    u_crop = (u_ndc + 1) * 112
    v_crop = (v_ndc + 1) * 112

    px = x1 + u_crop * (sq / 224)
    py = y1 + v_crop * (sq / 224)

    return np.stack([px, py], axis=1)

    return np.stack([px, py], axis=1)


def draw(img, joints2d, skeleton):
    out = img.copy()
    for i, (x, y) in enumerate(joints2d[:24]):
        if i >= len(SMPL_24_NAMES):
            break
        px, py = int(x), int(y)
        cv2.circle(out, (px, py), 5, (0, 255, 0), -1)
        cv2.putText(out, SMPL_24_NAMES[i], (px+4, py-4),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.35, (0, 255, 255), 1)
    for i, j in skeleton:
        if i < len(joints2d) and j < len(joints2d):
            p1 = tuple(joints2d[i].astype(int))
            p2 = tuple(joints2d[j].astype(int))
            cv2.line(out, p1, p2, (255, 100, 0), 2)
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--image',  required=True)
    parser.add_argument('--det',    required=True)
    parser.add_argument('--spin',   required=True)
    parser.add_argument('--smpl',   required=True)
    parser.add_argument('--output', default='output_joints.jpg')
    args = parser.parse_args()

    img = cv2.imread(args.image)
    assert img is not None
    h, w = img.shape[:2]

    # 1. detect
    detector = YOLOX(args.det, model_input_size=(416, 416), mode='human')
    detector.init()
    bboxes = detector(img)
    detector.release()
    assert len(bboxes) > 0, "No person detected"
    bbox = bboxes[0]
    print(f"bbox: {bbox}")

    # 2. SPIN
    inp = _preprocess(img, bbox)
    spin_eng = SPINEngine(args.spin)
    spin_eng.init()
    spin_out = spin_eng.infer([inp])
    spin_eng.release()
    global_orient, body_pose, pred_shape, pred_cam = spin_out

    # 3. SMPL (CPU onnx)
    smpl_sess = ort.InferenceSession(args.smpl, providers=['CPUExecutionProvider'])
    _, joints, _ = smpl_sess.run(None, {
        'global_orient': global_orient,
        'body':          body_pose,
        'betas':         pred_shape,
    })
    joints3d = joints[0]  # (45, 3)

    # 4. project & draw
    joints2d = project_joints(joints3d, pred_cam[0], bbox, w, h)
    result = draw(img, joints2d, SKELETON)

    cv2.imwrite(args.output, result)
    print(f"Saved to {args.output}")


if __name__ == '__main__':
    from acllite.acllite_resource import AclLiteResource
    r = AclLiteResource(); r.init()
    main()
    del r
