# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Ascend NPU pose estimation inference server for Orange Pi AIpro 20T (Ascend 310B). Pipeline: image → RTMDet (person detection) → bboxes → RTMPose/RTMPose3D (keypoints) → JSON results published over WebSocket/WebRTC.

## Hardware & Environment

- **Hardware**: Orange Pi AIpro 20T, Ascend 310B NPU
- **CANN**: `/usr/local/Ascend/` (must source `set_env.sh` before running)
- **ACLLite**: 
sys.path.insert(0, "/usr/local/Ascend/thirdpart/aarch64")
sys.path.insert(0, "/usr/local/Ascend/thirdpart/aarch64/acllite")、mod
- **Conda envs**: `rtmpose` (inference), `ais_env` (testing/benchmarking)
- **Models**: `.om` files in `models/om/` (compiled for Ascend via ATC tool)

## Commands

```bash
# Always source CANN env first
source /usr/local/Ascend/ascend-toolkit/set_env.sh
conda activate rtmpose

# Run server
bash run.sh server        # starts main.py in server mode

# Run integration test (best entry point to understand the full pipeline)
bash run.sh test          # runs test_engines_image.py

# Build C++ preprocess shared library
cd src/cpp && make        # produces preprocess.so
cd src/cpp && make clean

# Convert ONNX models to .om (Ascend)
bash convert_models.sh

# WebSocket client (receive results from board)
python client.py
```

## Architecture

### Core Pipeline (`src/`)

- **`src/config.py`** — all global defaults: model paths, thresholds, ports
- **`src/engines/base.py`** — `BaseACLEngine`: wraps `AclLiteModel`, provides `init()` / `infer(np_array)` / `release()`
- **`src/engines/object_detection/rtmdet.py`** — RTMDet person detector; outputs `dets(1,100,5)` + `labels(1,100)`; use `score_thr=0.25` (fp16 model scores are lower than fp32)
- **`src/engines/pose_estimation/rtmpose_batch.py`** — multi-person batch inference with ThreadPoolExecutor preprocess + dynamic batch NPU call
- **`src/engines/pose_estimation/rtmpose_batch_cpp.py`** — same but uses C++ preprocess via ctypes
- **`src/engines/solution/`** — `Body`, `WholeBody3d`: high-level wrappers combining det + pose
- **`src/runtime/pose_runtime.py`** — `PosePipelineRuntime`: central orchestrator; call `process_bgr_frame()` for inference, `publish()` fans out JSON to all listener queues
- **`src/cpp/preprocess.cpp`** — OpenMP-parallel warpAffine + normalize; built to `preprocess.so`
- **`src/cpp/preprocess_wrapper.py`** — ctypes wrapper; `PreprocessBuffer` pre-allocates memory for zero-copy batch preprocess

### Entry Points

- **`main.py`** — parses args, builds `PosePipelineRuntime`, launches local/WebSocket/WebRTC/HTTP server
- **`test_engines_image.py`** — best reference for the full inference workflow (read this first)

### Tests (`tests/`)

Organized by task: `task0_harness/`, `task1_rtmdet/`, `task2_batch/`, `task3_cpp/`

## Task History & Key Decisions

| Task | Result | Notes |
|------|--------|-------|
| Task 0 | Harness, data flow, git | `test_engines_image.py` is the canonical workflow reference |
| Task 1 | RTMDet Ascend integration | fp16 om → `score_thr=0.25`; reference `yolox.py` for interface |
| Task 2 | Batch sync inference | E2E 82ms→54.6ms (1.50x); AIPP doesn't support affine, preprocess stays on CPU |
| Task 3 Ph1 | C++ preprocess (OpenMP) | Preprocess 2.47x; E2E 54.7ms→45.6ms (1.20x); NPU 27ms is now the bottleneck |
| Task 3 Ph2 | Async NPU submit/wait API | `submit_nv12`/`wait_nv12` implemented; 310B `execute_async` is synchronous — no speedup; true overlap needs multi-thread pipeline (see Task 4) |
| Task 3 Ph3 | NV12 AIPP fast path | `RTMPoseBatchAipp`: warpAffine on Y/UV planes, no BGR conversion; E2E 106ms→77ms (1.39x) vs CPU-batch baseline |

## Task 4 — Multi-thread Pipeline (Next)

**Goal**: true det/preprocess ↔ NPU overlap via producer-consumer threads.

**Reference**: `deeplabv3_multi_thread_one_device/` — Huawei official C++ example showing the pattern:
- `PreprocessThread` self-loops, sends to `InferenceThread` without waiting
- `InferenceThread` calls `acl.mdl.execute` (sync) in its own thread, sends to `PostprocessThread`
- No explicit locks — `AclLiteThread` message queues provide all synchronization

**Python approach** (since we're in Python):
- `threading.Thread` + `queue.Queue` (not GIL-bound for ACL calls which release GIL)
- Thread 1: det + NV12 preprocess → put tensor batch in queue
- Thread 2: get tensor → `_execute_with_dynamic_batch_size` → put outputs in queue
- Thread 3: get outputs → postprocess → publish JSON
- Expected gain: det+preprocess (~25ms) overlaps with NPU (~27ms) → E2E ~30ms

**Key constraint**: ACL context must be set per thread (`acl.rt.set_context`) before any ACL call.

## Model Notes

- Precision ranking: `dynamic1248-fp32 ≈ dynamic816-fp32 > dynamic1248` (fp16)
- Keypoint differences between `RTMPose` and `RTMPoseBatch` are due to model precision, not bugs
- `RTMPoseBatch` correctness has been validated
- AIPP models in `models/om_aipp/`: NV12 input, on-chip YUV→RGB + normalize (no CPU cvtColor)
- `rtmpose-s-fp32-aipp-dymaic1248.om` — fp32 AIPP + dynamic batch 1/2/4/8; use with `RTMPoseBatchAipp`
- `yolox-tiny-aipp.om` — YOLOX AIPP NV12 input; use with `YOLOXAipp.call_nv12()`

## Reference

- `demo/rtmlib/` — upstream CPU/ONNX rtmlib baseline (reference only, not the inference path)
- `demo/dvpp.py` — DVPP VPC crop/resize wrapper (face ROI, rectangular crop only — no affine)
- `demo/async_infer.py` — ACL `execute_async` pattern (310B: synchronous in practice)
- `deeplabv3_multi_thread_one_device/` — Huawei C++ multi-thread pipeline reference (AclLiteThread + message queues)
