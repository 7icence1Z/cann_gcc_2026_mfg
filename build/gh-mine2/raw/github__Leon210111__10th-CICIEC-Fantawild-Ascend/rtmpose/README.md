# RTMPose — Ascend NPU Pose Estimation

Real-time multi-person pose estimation on Orange Pi AIpro 20T (Ascend 310B NPU).
Pipeline: H.264/BGR → RTMDet (person detection) → RTMPose (keypoints) → WebSocket/WebRTC JSON output.

## Hardware & Environment

| Item | Value |
|------|-------|
| Board | Orange Pi AIpro 20T |
| NPU | Ascend 310B |
| CANN | `/usr/local/Ascend/ascend-toolkit/` |
| Conda env | `rtmpose` (inference), `ais_env` (benchmarking) |

## Quick Start

```bash
# 1. Source CANN environment
source /usr/local/Ascend/ascend-toolkit/set_env.sh
conda activate rtmpose

# 2. Start inference server (WebSocket + WebRTC)
bash run.sh server

# 3. Run integration test
bash run.sh test

# 4. Benchmark pipeline vs sync
python debug_compare.py

# 5. Video end-to-end validation
python test_video_pipeline.py
```

## Data Flow

### Live (WebRTC browser stream)
```
Browser H.264 → aiortc decode
  → frame.reformat(format="nv12")        # direct NV12, no color conversion
  → YOLOXAipp.call_nv12()                # NV12 → AIPP → person bboxes
  → RTMPoseBatchAipp.call_nv12()         # NV12 warpAffine → AIPP → keypoints
  → publish JSON via WebSocket
```

### Offline (video file)
```
cv2.VideoCapture(h264) → BGR frame
  → bgr_to_nv12()
  → same NV12 pipeline above
  → draw_skeleton() → MP4 output
```

## Architecture

```
src/
├── config.py                          # global defaults (model paths, thresholds, ports)
├── engines/
│   ├── base.py                        # BaseACLEngine: init/infer/release
│   ├── object_detection/
│   │   ├── rtmdet.py                  # RTMDet person detector (fp16 om, score_thr=0.25)
│   │   └── yolox_aipp.py             # YOLOX AIPP NV12 detector
│   └── pose_estimation/
│       ├── rtmpose.py                 # single-person BGR inference
│       ├── rtmpose_batch.py           # dynamic batch + parallel preprocess
│       ├── rtmpose_batch_aipp.py      # NV12 AIPP fast path (recommended)
│       ├── rtmpose_batch_cpp.py       # C++ preprocess variant
│       └── rtmpose_pipeline.py        # multi-thread pipeline (det ↔ NPU overlap)
├── runtime/
│   └── pose_runtime.py               # PosePipelineRuntime: orchestrator + publisher
├── server/
│   ├── webrtc_server.py              # WebRTC track → NV12 → runtime
│   └── local_server.py              # local video/camera source
└── cpp/
    ├── preprocess.cpp                # OpenMP warpAffine + normalize
    └── preprocess_wrapper.py         # ctypes wrapper
```

## Models

| File | Input | Batch | Use with |
|------|-------|-------|----------|
| `models/om_aipp/yolox-tiny-aipp.om` | NV12 416×416 | 1 | `YOLOXAipp` |
| `models/om_aipp/rtmpose-s-fp32-aipp-dymaic1248.om` | NV12 192×256 | 1/2/4/8 | `RTMPoseBatchAipp` ✓ |
| `models/om/rtmdet-n-person.om` | BGR fp16 | 1 | `RTMDet` |
| `models/om/rtmpose_s_256x192_fp32.om` | BGR fp32 | 1 | `RTMPose` |

> All `.om` files are tracked via Git LFS.

## Performance (5 persons, fp32 AIPP, Ascend 310B)

| Mode | det | pose | E2E |
|------|-----|------|-----|
| Sync baseline | 20ms | 30ms | 50ms |
| Multi-thread pipeline | — | — | **38ms** (1.21x) |

Bottleneck: Python thread scheduling ~8ms. Task 5 targets C++ dispatch to reach ~30ms.

## Task History

| Task | Result |
|------|--------|
| Task 0 | Harness, data flow, git |
| Task 1 | RTMDet Ascend integration (fp16, score_thr=0.25) |
| Task 2 | Dynamic batch sync inference: 82ms→55ms (1.50x) |
| Task 3 Ph1 | C++ OpenMP preprocess: 2.47x preprocess speedup |
| Task 3 Ph2 | Async NPU API (310B execute_async is synchronous) |
| Task 3 Ph3 | NV12 AIPP fast path: 106ms→77ms (1.39x) |
| Task 4 | Multi-thread pipeline: 50ms→38ms (1.21x) |

## Build C++ Preprocess

```bash
cd src/cpp && make        # produces preprocess.so
cd src/cpp && make clean
```
