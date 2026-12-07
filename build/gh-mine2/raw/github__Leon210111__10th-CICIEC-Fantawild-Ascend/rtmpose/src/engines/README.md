# RTMPose Ascend Engine

基于 rtmlib 架构，适配昇腾 NPU 的姿态估计引擎。

## 📁 目录结构

```
src/engines/
├── base.py                          # BaseACLEngine - 昇腾推理基类
├── object_detection/                # 目标检测
│   ├── __init__.py
│   ├── yolox.py                    # YOLOX 检测器
│   └── post_processings.py         # NMS 等后处理
├── pose_estimation/                 # 姿态估计
│   ├── __init__.py
│   ├── rtmpose.py                  # RTMPose 两阶段
│   ├── pre_processings.py          # Affine transform, bbox处理
│   └── post_processings.py         # SimCC解码, COCO->OpenPose转换
├── solution/                        # 高级封装
│   ├── __init__.py
│   └── body.py                     # Body 类 (类似 rtmlib)
└── visualization/                   # 可视化
    ├── __init__.py
    └── draw.py                     # draw_skeleton 可视化
```

## 🚀 使用方法

### 方法 1: 使用 Body 高级封装（推荐）

```python
from src.engines import Body, draw_skeleton
import cv2

# 初始化 Body 类（两阶段：检测器 + 姿态估计）
body = Body(
    det='/path/to/yolox_m_640x640_aipp.om',
    det_input_size=(640, 640),
    pose='/path/to/rtmpose_m_256x192_aipp.om',
    pose_input_size=(256, 192),
    to_openpose=False,  # True 转换为 OpenPose 格式
    backend='ascend',
    device='npu'
)

# 读取图像
img = cv2.imread('test.jpg')

# 推理
keypoints, scores = body(img)

# 可视化
img_show = draw_skeleton(img, keypoints, scores,
                         openpose_skeleton=False,
                         kpt_thr=0.4)

cv2.imwrite('result.jpg', img_show)

# 释放资源
body.release()
```

### 方法 2: 单独使用检测器和姿态估计器

```python
from src.engines import YOLOX, RTMPose, draw_skeleton
import cv2

# 初始化检测器
detector = YOLOX(
    onnx_model='/path/to/yolox_m_640x640_aipp.om',
    model_input_size=(640, 640),
    mode='human',  # 只检测人
    nms_thr=0.45,
    score_thr=0.3
)
detector.init()

# 初始化姿态估计器
pose_estimator = RTMPose(
    onnx_model='/path/to/rtmpose_m_256x192_aipp.om',
    model_input_size=(256, 192),
    to_openpose=False
)
pose_estimator.init()

# 读取图像
img = cv2.imread('test.jpg')

# 检测人
bboxes = detector(img)
print(f"检测到 {len(bboxes)} 个人")

# 姿态估计
keypoints, scores = pose_estimator(img, bboxes=bboxes)

# 可视化
img_show = draw_skeleton(img, keypoints, scores, kpt_thr=0.4)
cv2.imwrite('result.jpg', img_show)

# 释放资源
detector.release()
pose_estimator.release()
```

## 📝 AIPP 配置文件

已为三个模型生成 AIPP 配置：

```
models/aipp_configs/
├── yolox_m_640x640_aipp.cfg          # YOLOX-M 检测器
├── rtmpose_m_256x192_aipp.cfg        # RTMPose-M 姿态估计
└── rtmw_dw_x_l_256x192_aipp.cfg      # RTMW Wholebody 模型
```

### 转换 ONNX 到 OM 模型

```bash
# YOLOX-M
atc --model=yolox_m_8xb8-300e_humanart-c2c7a14a.onnx \
    --framework=5 \
    --output=yolox_m_640x640_aipp \
    --soc_version=Ascend310P3 \
    --insert_op_conf=../aipp_configs/yolox_m_640x640_aipp.cfg

# RTMPose-M
atc --model=rtmpose-m_simcc-body7_pt-body7_420e-256x192-e48f03d0_20230504.onnx \
    --framework=5 \
    --output=rtmpose_m_256x192_aipp \
    --soc_version=Ascend310P3 \
    --insert_op_conf=../aipp_configs/rtmpose_m_256x192_aipp.cfg

# RTMW-DW-X-L
atc --model=rtmw-dw-x-l_simcc-cocktail14_270e-256x192_20231122.onnx \
    --framework=5 \
    --output=rtmw_dw_x_l_256x192_aipp \
    --soc_version=Ascend310P3 \
    --insert_op_conf=../aipp_configs/rtmw_dw_x_l_256x192_aipp.cfg
```

## 🔧 与 rtmlib 的对应关系

| rtmlib | 昇腾引擎 | 说明 |
|--------|---------|------|
| `BaseTool` | `BaseACLEngine` | 模型加载和推理基类 |
| `YOLOX` | `YOLOX` | 检测器（输入改为 NV12） |
| `RTMPose` | `RTMPose` | 姿态估计器（输入改为 NV12） |
| `Body` | `Body` | 高级封装类 |
| `draw_skeleton` | `draw_skeleton` | 可视化函数 |
| ONNX Runtime | ACL (acllite) | 推理后端 |
| BGR numpy | NV12 bytes | 输入格式 |

## ⚡ 性能优化

### AIPP 加速

AIPP 在 NPU 上完成以下操作，无需 CPU 参与：

- ✅ 色彩空间转换 (NV12 -> RGB)
- ✅ 归一化 (mean/std)
- ✅ 数据类型转换 (uint8 -> float32)

### 输入格式

- **rtmlib**: BGR (numpy) -> 需要 CPU 预处理
- **昇腾引擎**: NV12 (bytes) -> 直接送入 AIPP，零拷贝

### H.264 视频流

对于 H.264 视频流，可以直接使用 YUV420P 平面：

```python
# 解码 H.264 得到 YUV420P
y_plane, u_plane, v_plane = decode_h264_frame(...)

# 直接推理（无需转 BGR）
# TODO: 需要在 YOLOX 和 RTMPose 中添加 detect_yuv420p 方法
```

## 📊 与原 RTMpose 项目的区别

| 特性 | 原 RTMpose 项目 | 新引擎 |
|------|----------------|--------|
| 代码结构 | 扁平化 | 模块化（仿 rtmlib） |
| 后处理 | 分散在各引擎 | 统一在 post_processings.py |
| 可视化 | 自定义 | 复用 rtmlib 的 draw_skeleton |
| 格式转换 | 无 | 支持 COCO->OpenPose |
| 易用性 | 需要手动管理 | Body 类一键调用 |

## 🎯 下一步

1. ✅ 完成基础架构迁移
2. ⬜ 实现 RTMO 单阶段支持
3. ⬜ 添加 Wholebody 支持
4. ⬜ 添加 YUV420P 直接输入支持
5. ⬜ 性能基准测试

## 📖 参考

- [rtmlib](https://github.com/Tau-J/rtmlib) - 原始 ONNX 实现
- [MMPose](https://github.com/open-mmlab/mmpose) - 模型训练框架
