"""Visualize RTMPoseBatchCpp results."""
import cv2, numpy as np, sys, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.engines.object_detection import YOLOX
from src.engines.pose_estimation.rtmpose_batch_cpp import RTMPoseBatchCpp
from src.visualization import draw_skeleton

if __name__ == "__main__":
    from acllite.acllite_resource import AclLiteResource
    acl_resource = AclLiteResource(); acl_resource.init()

    det  = YOLOX('models/om/yolox_tiny_416x416.om', model_input_size=(416,416), score_thr=0.4)
    det.init()
    pose = RTMPoseBatchCpp('models/om/rtmpose-s-dynamic1248-fp32.om', model_input_size=(192,256))
    pose.init()

    img = cv2.imread('assets/tests/coco/000000197388.jpg')
    bboxes = det(img); pose(img, bboxes)  # warmup

    N = 5; t0 = time.time()
    for _ in range(N):
        bboxes = det(img)
        keypoints, scores = pose(img, bboxes)
    print(f"Detected {len(keypoints)} person(s), {(time.time()-t0)/N*1000:.1f}ms")

    img_show = draw_skeleton(img, keypoints, scores, openpose_skeleton=False, kpt_thr=0.2)
    os.makedirs('outputs', exist_ok=True)
    cv2.imwrite('outputs/test_cpp_result.jpg', img_show)
    print("Saved to outputs/test_cpp_result.jpg")

    pose.release(); det.release(); del acl_resource
