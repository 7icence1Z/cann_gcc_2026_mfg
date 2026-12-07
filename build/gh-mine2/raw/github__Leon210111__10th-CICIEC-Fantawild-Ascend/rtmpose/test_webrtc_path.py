"""Validate WebRTC NV12 path using a local h264 file as input."""
import sys, asyncio, cv2, numpy as np
sys.path.insert(0, '.')
sys.path.insert(0, "/usr/local/Ascend/thirdpart/aarch64")
sys.path.insert(0, "/usr/local/Ascend/thirdpart/aarch64/acllite")
from src.runtime.pose_runtime import PosePipelineRuntime
import src.config as cfg

VIDEO = '/home/HwHiAiUser/nvme/ai_development/RTMpose/assets/h264/test_baseline.h264'

runtime = PosePipelineRuntime(
    det_model=cfg.DET_MODEL_PATH_AIPP,
    pose_model=cfg.POSE_MODEL_PATH_AIPP,
    model_type='body',
    det_input_size=cfg.DET_INPUT_SIZE,
    pose_input_size=cfg.POSE_INPUT_SIZE,
    output_dir=cfg.OUTPUT_DIR,
    use_aipp=True,
)
runtime.initialize()

async def run():
    await runtime.start_processing(source='local_test')
    cap = cv2.VideoCapture(VIDEO)
    n, ok = 0, 0
    while True:
        ret, bgr = cap.read()
        if not ret:
            break
        h, w = bgr.shape[:2]
        h, w = h - h%2, w - w%2
        bgr = bgr[:h, :w]
        yuv = cv2.cvtColor(bgr, cv2.COLOR_BGR2YUV_I420)
        y = yuv[:h]                    # shape (h, w)
        uv_raw = yuv[h:].reshape(h//2, w)  # shape (h//2, w)
        result = await runtime.process_nv12_frame(y, uv_raw, (h, w))
        n += 1
        if result is not None:
            ok += 1
            if ok == 1:
                print(f'[OK] frame {n}: {result["count"]} persons detected')
    cap.release()
    await runtime.stop_processing()
    print(f'Total: {n} frames, {ok} results (1-frame pipeline lag expected)')
    await runtime.shutdown()

asyncio.run(run())
