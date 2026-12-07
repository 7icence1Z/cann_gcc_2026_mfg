"""Compare RTMDet NPU detection across different score thresholds."""
import sys, os, cv2, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.engines.object_detection.rtmdet import RTMDet  # triggers acllite path injection
from acllite.acllite_resource import AclLiteResource

acl_resource = AclLiteResource()
acl_resource.init()

MODEL = 'models/om/rtmdet-n-person.om'
IMAGES = [
    'assets/tests/own/test1_ref_frame00.jpg',
    'assets/tests/own/cam1_frame_0001.jpg',
    '/home/HwHiAiUser/nvme/ai_development/rtmpose/assets/tests/coco/000000000785.jpg'
]
THRESHOLDS = [0.20, 0.25, 0.30, 0.35]

det = RTMDet(MODEL, model_input_size=(320, 320), score_thr=0.0)
det.init()
det(cv2.imread(IMAGES[0]))  # warmup

for img_path in IMAGES:
    img = cv2.imread(img_path)
    if img is None:
        print(f"[SKIP] {img_path}")
        continue
    inp, scale = det.preprocess(img)
    outputs = det.infer([inp])
    dets = outputs[0][0]
    labels = outputs[1][0]
    scores = dets[:, 4]

    print(f"\n=== {os.path.basename(img_path)} ({img.shape[1]}x{img.shape[0]}) ===")
    print(f"  All scores (>0.1): {sorted(scores[scores>0.1], reverse=True)}")
    for thr in THRESHOLDS:
        mask = (scores > thr) & (labels == 0)
        n = mask.sum()
        boxes = dets[mask, :4] / scale
        print(f"  thr={thr:.2f} -> {n} person(s)", end="")
        for b in boxes:
            print(f"  [{b[0]:.0f},{b[1]:.0f},{b[2]:.0f},{b[3]:.0f}]", end="")
        print()

det.release()
del acl_resource
