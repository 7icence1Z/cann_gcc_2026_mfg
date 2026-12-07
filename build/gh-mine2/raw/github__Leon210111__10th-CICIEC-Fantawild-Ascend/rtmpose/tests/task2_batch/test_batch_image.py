"""Test RTMPoseBatch with visualization - validates dynamic batch inference correctness."""
import cv2
import numpy as np
import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.engines.object_detection import RTMDet,YOLOX
from src.engines.pose_estimation.rtmpose_batch import RTMPoseBatch
from src.visualization import draw_skeleton

if __name__ == "__main__":
    from acllite.acllite_resource import AclLiteResource
    acl_resource = AclLiteResource()
    acl_resource.init()

    det_model  = "/home/HwHiAiUser/nvme/ai_development/rtmpose/models/om/yolox_tiny_416x416.om"
    pose_model = "/home/HwHiAiUser/nvme/ai_development/rtmpose/models/om/rtmpose-s-dynamic1248.om"
    test_image = "assets/tests/coco/000000197388.jpg"
    output_path = "outputs/test_batch_result.jpg"

    det  = YOLOX(det_model, model_input_size=(416,416), score_thr=0.4)
    det.init()
    pose = RTMPoseBatch(pose_model, model_input_size=(192, 256))
    pose.init()

    img = cv2.imread(test_image)
    print(f"Image: {img.shape}")

    # warmup
    bboxes = det(img)
    pose(img, bboxes)

    # timed
    N = 5
    t0 = time.time()
    for _ in range(N):
        bboxes = det(img)
        keypoints, scores = pose(img, bboxes)
    total = (time.time() - t0) / N * 1000

    print(f"Detected {len(keypoints)} person(s)")
    print(f"Total: {total:.1f} ms ({1000/total:.1f} FPS)")
    print(f"Score stats: min={scores.min():.3f} max={scores.max():.3f} mean={scores.mean():.3f}")

    img_show = draw_skeleton(img, keypoints, scores, openpose_skeleton=False, kpt_thr=0.2)
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    cv2.imwrite(output_path, img_show)
    print(f"Result saved to: {output_path}")

    pose.release()
    det.release()
    del acl_resource
