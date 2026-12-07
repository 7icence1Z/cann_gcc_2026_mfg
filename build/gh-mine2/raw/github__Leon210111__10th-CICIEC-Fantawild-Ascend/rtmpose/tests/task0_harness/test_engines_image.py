"""Test script for RTMPose Ascend Engine.

This script demonstrates how to use the new engine structure.
"""

import cv2
import numpy as np
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.engines import Body, WholeBody3d
from src.visualization import draw_skeleton


def test_body_pipeline():
    """Test Body class with two-stage pipeline."""

    print("=" * 60)
    print("Testing Body Pipeline (Detector + Pose Estimator)")
    print("=" * 60)

    # Model paths (update these to your actual model paths)
    # det_model = "/home/HwHiAiUser/nvme/ai_development/rtmpose/models/om/rtmdet-n-person.om"
    det_model = "/home/HwHiAiUser/nvme/ai_development/rtmpose/models/om/yolox_tiny_416x416.om"
    pose_model = "/home/HwHiAiUser/nvme/ai_development/rtmpose/models/om/rtmpose-s-fp32_x86.om"

    # Check if models exist
    if not os.path.exists(det_model):
        print(f"⚠️  Detection model not found: {det_model}")
        print("Please convert ONNX models to OM format first.")
        return

    if not os.path.exists(pose_model):
        print(f"⚠️  Pose model not found: {pose_model}")
        print("Please convert ONNX models to OM format first.")
        return

    # Initialize Body
    print("\n1. Initializing Body pipeline...")
    body = Body(
        det=det_model,
        det_choice="YOLO",
        det_input_size=(416, 416),
        pose=pose_model,
        pose_input_size=(192, 256),
        to_openpose=False,
        backend='ascend',
        device='npu'
    )

    # Load test image
    test_image = "/home/HwHiAiUser/nvme/ai_development/rtmpose/assets/tests/coco/000000197388.jpg"
    if not os.path.exists(test_image):
        print(f"\n⚠️  Test image not found: {test_image}")
        print("Creating a dummy image for testing...")
        img = np.zeros((480, 640, 3), dtype=np.uint8)
    else:
        print(f"\n2. Loading test image: {test_image}")
        img = cv2.imread(test_image)

    print(f"   Image shape: {img.shape}")

    # Run inference
    print("\n3. Running inference...")
    import time
    # warmup
    body(img)
    # timed breakdown
    N = 5
    t_det_pre, t_det_infer, t_det_post = 0, 0, 0
    t_pose_pre, t_pose_infer, t_pose_post = 0, 0, 0

    for _ in range(N):
        t = time.time(); inp, ratio = body.det_model.preprocess(img); t_det_pre += time.time() - t
        t = time.time(); raw = body.det_model.infer([inp]); t_det_infer += time.time() - t
        t = time.time(); bboxes = body.det_model.postprocess(raw, ratio); t_det_post += time.time() - t

        for bbox in bboxes:
            t = time.time(); pi, c, s = body.pose_model.preprocess(img, bbox); t_pose_pre += time.time() - t
            t = time.time(); po = body.pose_model.infer([pi]); t_pose_infer += time.time() - t
            t = time.time(); body.pose_model.postprocess(po, c, s); t_pose_post += time.time() - t

    n_pose = N * len(bboxes)
    print(f"  Det preprocess:  {t_det_pre/N*1000:.1f} ms")
    print(f"  Det inference:   {t_det_infer/N*1000:.1f} ms")
    print(f"  Det postprocess: {t_det_post/N*1000:.1f} ms")
    print(f"  Pose preprocess: {t_pose_pre/n_pose*1000:.1f} ms x{len(bboxes)}")
    print(f"  Pose inference:  {t_pose_infer/n_pose*1000:.1f} ms x{len(bboxes)}")
    print(f"  Pose postprocess:{t_pose_post/n_pose*1000:.1f} ms x{len(bboxes)}")
    total = (t_det_pre+t_det_infer+t_det_post+t_pose_pre+t_pose_infer+t_pose_post)/N*1000
    print(f"  Total: {total:.1f} ms ({1000/total:.1f} FPS)")

    keypoints, scores = body(img)
    # print(len(keypoints), len(scores))
    print(f"   Detected {len(keypoints)} person(s)")
    if len(keypoints) > 0:
        print(f"   Keypoints shape: {keypoints.shape}")
        print(f"   Scores shape: {scores.shape}")
        print(f"   Score stats: min={scores.min():.3f} max={scores.max():.3f} mean={scores.mean():.3f}")

    # Visualize
    print("\n4. Visualizing results...")
    img_show = draw_skeleton(img, keypoints, scores,
                             openpose_skeleton=False,
                             kpt_thr=0.4)

    # Save result
    output_path = "/home/HwHiAiUser/nvme/ai_development/rtmpose/outputs/test_result17.jpg"
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    cv2.imwrite(output_path, img_show)
    print(f"   Result saved to: {output_path}")

    # Release resources
    print("\n5. Releasing resources...")
    body.release()

    print("\n✅ Test completed successfully!")

def test_wholebody3d_pipeline():
    """Test Body class with two-stage pipeline."""

    print("=" * 60)
    print("Testing 3D Body Pipeline (Detector + Pose Estimator)")
    print("=" * 60)

    # Model paths (update these to your actual model paths)
    det_model = "/home/HwHiAiUser/nvme/ai_development/rtmpose/models/om/yolox_tiny_416x416.om"
    pose_model = "/home/HwHiAiUser/nvme/ai_development/rtmpose/models/om/rtmpose3d_x_384x288.om"

    # Check if models exist
    if not os.path.exists(det_model):
        print(f"⚠️  Detection model not found: {det_model}")
        print("Please convert ONNX models to OM format first.")
        return

    if not os.path.exists(pose_model):
        print(f"⚠️  Pose model not found: {pose_model}")
        print("Please convert ONNX models to OM format first.")
        return

    # Initialize Body
    print("\n1. Initializing Body pipeline...")
    wholebody3d = WholeBody3d(
        det=det_model,
        det_input_size=(416, 416),
        pose=pose_model,
        pose_input_size=(288, 384),
        to_openpose=False,
        backend='ascend',
        device='npu'
    )

    # Load test image
    test_image = "/home/HwHiAiUser/nvme/ai_development/rtmpose/assets/tests/own/test1_ref_frame00.jpg"
    if not os.path.exists(test_image):
        print(f"\n⚠️  Test image not found: {test_image}")
        print("Creating a dummy image for testing...")
        img = np.zeros((480, 640, 3), dtype=np.uint8)
    else:
        print(f"\n2. Loading test image: {test_image}")
        img = cv2.imread(test_image)

    print(f"   Image shape: {img.shape}")

    # Run inference
    print("\n3. Running inference...")
    import time
    # warmup
    wholebody3d(img)
    # timed breakdown
    N = 5
    t_det_pre, t_det_infer, t_det_post = 0, 0, 0
    t_pose_pre, t_pose_infer, t_pose_post = 0, 0, 0

    for _ in range(N):
        t = time.time(); inp, ratio = wholebody3d.det_model.preprocess(img); t_det_pre += time.time() - t
        t = time.time(); raw = wholebody3d.det_model.infer([inp]); t_det_infer += time.time() - t
        t = time.time(); bboxes = wholebody3d.det_model.postprocess(raw, ratio); t_det_post += time.time() - t

        for bbox in bboxes:
            t = time.time(); pi, c, s = wholebody3d.pose_model.preprocess(img, bbox); t_pose_pre += time.time() - t
            t = time.time(); po = wholebody3d.pose_model.infer([pi]); t_pose_infer += time.time() - t
            t = time.time(); wholebody3d.pose_model.postprocess(po, c, s); t_pose_post += time.time() - t

    n_pose = N * len(bboxes)
    print(f"  Det preprocess:  {t_det_pre/N*1000:.1f} ms")
    print(f"  Det inference:   {t_det_infer/N*1000:.1f} ms")
    print(f"  Det postprocess: {t_det_post/N*1000:.1f} ms")
    print(f"  Pose preprocess: {t_pose_pre/n_pose*1000:.1f} ms x{len(bboxes)}")
    print(f"  Pose inference:  {t_pose_infer/n_pose*1000:.1f} ms x{len(bboxes)}")
    print(f"  Pose postprocess:{t_pose_post/n_pose*1000:.1f} ms x{len(bboxes)}")
    total = (t_det_pre+t_det_infer+t_det_post+t_pose_pre+t_pose_infer+t_pose_post)/N*1000
    print(f"  Total: {total:.1f} ms ({1000/total:.1f} FPS)")

    keypoints, scores, keypoints_simcc, keypoints_2d = wholebody3d(img)
    # print(len(keypoints), len(scores))
    print(f"   Detected {len(keypoints)} person(s)")
    if len(keypoints) > 0:
        print(f"   Keypoints shape: {keypoints.shape}")
        print(f"   Scores shape: {scores.shape}")
        print(f"   Score stats: min={scores.min():.3f} max={scores.max():.3f} mean={scores.mean():.3f}")

    # Visualize
    print("\n4. Visualizing results...")
    img_show = draw_skeleton(img, keypoints_2d, scores,
                             openpose_skeleton=False,
                             kpt_thr=0.2)

    # Save result
    output_path = "/home/HwHiAiUser/nvme/ai_development/rtmpose/outputs/test_result17.jpg"
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    cv2.imwrite(output_path, img_show)
    print(f"   Result saved to: {output_path}")

    # Release resources
    print("\n5. Releasing resources...")
    wholebody3d.release()

    print("\n✅ Test completed successfully!")

def test_import():
    """Test if all modules can be imported."""

    print("=" * 60)
    print("Testing Module Imports")
    print("=" * 60)

    try:
        from src.engines import BaseACLEngine
        print("✅ BaseACLEngine imported")
    except Exception as e:
        print(f"❌ BaseACLEngine import failed: {e}")

    try:
        from src.engines import YOLOX
        print("✅ YOLOX imported")
    except Exception as e:
        print(f"❌ YOLOX import failed: {e}")

    try:
        from src.engines import RTMPose
        print("✅ RTMPose imported")
    except Exception as e:
        print(f"❌ RTMPose import failed: {e}")
    
    try:
        from src.engines import RTMPose3d
        print("✅ RTMPose3d imported")
    except Exception as e:
        print(f"❌ RTMPose import failed: {e}")

    try:
        from src.engines import Body
        print("✅ Body imported")
    except Exception as e:
        print(f"❌ Body import failed: {e}")
    
    try:
        from src.engines import WholeBody3d
        print("✅ WholeBody3d imported")
    except Exception as e:
        print(f"❌ Body import failed: {e}")

    try:
        from src.engines import draw_skeleton, draw_bbox
        print("✅ Visualization functions imported")
    except Exception as e:
        print(f"❌ Visualization import failed: {e}")

    try:
        from src.engines.pose_estimation import get_simcc_maximum, convert_coco_to_openpose
        print("✅ Post-processing functions imported")
    except Exception as e:
        print(f"❌ Post-processing import failed: {e}")

    try:
        from src.engines.object_detection import multiclass_nms
        print("✅ NMS function imported")
    except Exception as e:
        print(f"❌ NMS import failed: {e}")

    print("\n✅ All imports successful!")


if __name__ == "__main__":
    from acllite.acllite_resource import AclLiteResource
    acl_resource = AclLiteResource()
    acl_resource.init()

    test_body_pipeline()
    #test_wholebody3d_pipeline()
    del acl_resource
