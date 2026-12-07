"""Verify spin_full.om vs spin_full.onnx on the same input.

Usage:
    python src/verify_om_vs_onnx.py \
        --image /path/to/image.jpg \
        --onnx  models/spin_full.onnx \
        --om    models/spin_full.om \
        --det   /path/to/yolox_tiny_416x416.om
"""

import sys
import argparse
import numpy as np
import cv2

sys.path.insert(0, '/home/HwHiAiUser/nvme/ai_development/mmhuman3d/src')
sys.path.insert(0, '/home/HwHiAiUser/nvme/ai_development/rtmpose/src')

from spin_pipeline import _preprocess, SPINEngine
from engines.object_detection.yolox import YOLOX

OUTPUTS = ['global_orient', 'body_pose', 'pred_shape', 'pred_cam']


def run_onnx(onnx_path: str, inp: np.ndarray) -> list:
    import onnxruntime as ort
    sess = ort.InferenceSession(onnx_path, providers=['CPUExecutionProvider'])
    return sess.run(None, {'image': inp})


def run_om(om_path: str, inp: np.ndarray) -> list:
    eng = SPINEngine(om_path)
    eng.init()
    outputs = eng.infer([inp])
    eng.release()
    return outputs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--image', required=True)
    parser.add_argument('--onnx',  required=True)
    parser.add_argument('--om',    required=True)
    parser.add_argument('--det',   required=True, help='YOLOX om model path')
    args = parser.parse_args()

    img = cv2.imread(args.image)
    assert img is not None, f"Cannot read {args.image}"

    # Step 1: detect person with YOLOX
    print("Running YOLOX detection...")
    detector = YOLOX(args.det, model_input_size=(416, 416), mode='human')
    detector.init()
    bboxes = detector(img)
    detector.release()

    assert len(bboxes) > 0, "No person detected in image"
    bbox = bboxes[0]
    print(f"Detected bbox: {bbox}")

    # Step 2: preprocess with real bbox
    inp = _preprocess(img, bbox)
    print(f"Input shape: {inp.shape}, dtype: {inp.dtype}")

    # Step 3: run both backends
    print(f"Running ONNX ({args.onnx})...")
    onnx_out = run_onnx(args.onnx, inp)

    print(f"Running OM   ({args.om})...")
    om_out = run_om(args.om, inp)

    # Step 4: compare
    print("\n{:<16} {:>14} {:>14}  {}".format(
        'Output', 'max_abs_diff', 'mean_abs_diff', 'Status'))
    print('-' * 60)
    all_pass = True
    for name, o_ref, o_npu in zip(OUTPUTS, onnx_out, om_out):
        diff = np.abs(o_ref.astype(np.float32) - o_npu.astype(np.float32))
        max_d  = diff.max()
        mean_d = diff.mean()
        status = 'PASS' if max_d < 1e-2 else 'WARN'
        if status == 'WARN':
            all_pass = False
        print(f"{name:<16} {max_d:>14.6e} {mean_d:>14.6e}  {status}")

    print()
    print("Overall:", "PASS" if all_pass else "WARN - check outputs above")


if __name__ == '__main__':
    from acllite.acllite_resource import AclLiteResource
    acl_resource = AclLiteResource()
    acl_resource.init()
    main()
    del acl_resource
