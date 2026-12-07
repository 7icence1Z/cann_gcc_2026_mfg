# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Environment

- **Hardware**: Orange Pi AIpro 20T, Ascend 310B NPU
- **Conda env**: `rtmpose` (inference), `ais_env` (testing)
- **CANN**: `/usr/local/Ascend/`
- **ACLLite**:
  ```python
  sys.path.insert(0, "/usr/local/Ascend/thirdpart/aarch64")
  sys.path.insert(0, "/usr/local/Ascend/thirdpart/aarch64/acllite")
  ```
- **Run scripts**: `conda run -n rtmpose python <script>`

## Architecture

### Data Flow

```
video/kunkun.mp4
  → YOLOX (person detection, models/yolox_tiny_416x416.om)
  → SPINEngine (SMPL regression, models/spin_full.om)
  → axis-angle per joint (24 joints)
  → RedisClient.store("SPIN_TCP:BoneAxis", json)
  → downstream consumer (Unity)
```

### Key Components

| Path | Role |
|---|---|
| `src/spin_pipeline.py` | `SpinPipeline`: YOLOX → SPIN two-stage inference (reference)|
| `src/direct_spin_pipeline.py` | `DirectSpinPipeline`: SPIN without detection (Task 5)|
| `redis/redis_client.py` | `RedisClient`: thin wrapper over `redis.Redis` (RPUSH/LPOP) (read-only reference)|
| `redis/producer.py` | Demo: pushes dummy 24-bone packets to Redis at 5 Hz (read-only reference)|
| `redis/video_spin_producer.py` | **Task 4**: processes `video/kunkun.mp4`, pushes smoothed axis-angle data |
| `redis/video_direct_spin_producer.py` | **Task 5**: direct SPIN pipeline without YOLOX detection |
| `redis/bone_smooth.py` | smooth axis-angle (read-only reference) |
| `models/` | `.om` (NPU) and `.onnx` models (read-only) |
| `demo/` | mmhuman3d framework reference code (read-only reference) |
| `../rtmpose/src/engines` | acl reference code (read-only reference) |

### SPIN Output → Redis Packet Format

SPIN outputs axis-angle per joint. The 24-joint order stored in `SPIN_TCP:BoneAxis`:

```
pelvis(global_orient), left_hip, right_hip, spine1, left_knee, right_knee,
spine2, left_ankle, right_ankle, spine3, left_foot, right_foot, neck,
left_collar, right_collar, head, left_shoulder, right_shoulder,
left_elbow, right_elbow, left_wrist, right_wrist, left_hand, right_hand
```

Redis packet JSON: `{"bone_axis": [[x,y,z], ...]}` — 24 entries, index 0 = pelvis/global_orient.
-> (this task) Redis packet JSON: { "bone_axis": [[x,y,z], ...], "root_position": [x, y, z]}

`SpinPipeline.__call__` returns JSON with keys: `global_orient` (1×3), `body_pose` (23×3), `pred_shape` (10,), `pred_cam` (3,), `bbox`.

### ACLLite Integration

`SPINEngine` and `YOLOX` both inherit from `BaseACLEngine` (from ACLLite). Call `.init()` before inference, `.release()` when done. `sys.path` must include both `/usr/local/Ascend/thirdpart/aarch64` and `.../acllite`.

## Tasks Roadmap

- **Task 0** ✅ Harness setup (claude.md, task.json, git)
- **Task 1** ✅ SPIN om preprocessing pipeline (`src/spin_pipeline.py`)
- **Task 2** ✅ Video → SPIN → Redis (`redis/video_spin_producer.py`)
- **Task 3** ✅ Causal axis-angle smoothing (redis/smooth.py)
- **Task 4** ✅ Add human root position to the Redis packet
- **Task 5** 🔴 Direct image → SPIN pipeline without YOLOX detection (this task)

## Task 4
*Objective*
Currently the Redis data only contains per-joint rotations (bone_axis). To drive a character in 3D space, we also need the root position (common "pelvis" location) in camera/world coordinates. This task must:
1. Derive the root position from existing SPIN output
2. Keep implementation loosely coupled
3. Maintain the single-command invocation: conda run -n rtmpose python redis/video_spin_producer.py

*Steps*
1. Analysis: Whether it is possible to provide the position of one bone? Which joint provides the spatial coordinate and how?
2. Implementation Plan.
3. Modify code files.

*Attention*
Note that this task is unrelated to the models or other things such as content in dictionary models, demo or ../rtmpose. Don't need to waste tokens reading them. Keypoint is to figure out how to compute the position [x, y, z] for root bone.

## Task 4 Implementation Plan

### Root position derivation
Derived from `pred_cam = [s, tx_cam, ty_cam]` + `bbox` + frame size, using SPIN weak-perspective formula:
```python
tz = 2 * focal / (img_size * s)          # focal=5000, img_size=224
tx = tx_cam + (2*cx - img_w) / img_w / s
ty = ty_cam + (2*cy - img_h) / img_h / s
root_position = [tx, ty, tz]             # pelvis in camera space
```

### Smoothing: EMA (alpha=0.4)
Root position uses EMA (same alpha as BoneSmoother for rotations). Inlined as `RootPositionSmoother` in `video_spin_producer.py` — no new file.

```python
class RootPositionSmoother:
    def __init__(self, alpha=0.4):
        self._prev = None
    def smooth(self, pos):
        if self._prev is None:
            self._prev = pos[:]
        else:
            self._prev = [alpha*p + (1-alpha)*q for p, q in zip(pos, self._prev)]
        return self._prev[:]
```

### Changes to `redis/video_spin_producer.py` only
1. Add `compute_root_position(pred_cam, bbox, img_w, img_h)` function
2. Add `RootPositionSmoother(alpha=0.4)` class
3. Update `build_packet(spin_result, img_w, img_h)` to include `root_position`
4. In `main()`: read frame dims once, instantiate smoother, apply after `build_packet`

## Run Task 4

```bash
conda run -n rtmpose python redis/video_spin_producer.py
```

## Task 5

*Objective*
Create an alternative pipeline that skips YOLOX detection and feeds images directly to SPIN. This reduces computational overhead for controlled environments where person location is known.

*Architecture*
```
video/kunkun.mp4
  → DirectSpinPipeline (no detection)
  → SPINEngine (SMPL regression, models/spin_full.om)
  → axis-angle per joint (24 joints) + root position
  → RedisClient.store("SPIN_TCP:BoneAxis", json)
```

*Implementation*
- `src/direct_spin_pipeline.py`: `DirectSpinPipeline` class wraps `SPINEngine` without YOLOX
- `redis/video_direct_spin_producer.py`: Demo script with bbox mode options

*Usage*
```bash
# Full frame (person should be centered)
conda run -n rtmpose python redis/video_direct_spin_producer.py

# Center 80% crop (better quality)
conda run -n rtmpose python redis/video_direct_spin_producer.py --bbox center

# Manual bbox
conda run -n rtmpose python redis/video_direct_spin_producer.py --bbox 100,50,500,600
```

*Limitations*
- **Not suitable for**: multi-person scenes, off-center subjects, small subjects
- **Best for**: single person, centered, fills >50% of frame
- **Quality**: Lower than detection-based pipeline for general videos
