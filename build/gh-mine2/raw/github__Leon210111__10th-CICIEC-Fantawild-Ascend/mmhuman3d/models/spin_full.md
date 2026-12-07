# SPIN Full ONNX 模型说明

## 模型简介

本模型是 SPIN 神经网络推理部分的完整导出，在 ResNet50 backbone + HMRHead 基础上，增加了旋转矩阵到轴角的转换，输出可直接对接 SMPL body model。

- 原始框架：mmhuman3d
- 配置文件：`configs/spin/resnet50_spin_pw3d.py`
- 原始 checkpoint：`checkpoints/resnet50_spin_pw3d-e1d70119_20220708.pth`
- 训练数据集：H36M / MPI-INF-3DHP / LSP / LSPET / MPII / COCO
- 评估数据集：3DPW (PW3D)

## 网络结构

```
输入图像
  └─► ResNet50 (out_indices=[3], 输出 2048 维特征图)
        └─► Global Average Pooling → (1, 2048)
              └─► HMRHead (3 次迭代回归) → pred_pose (1,24,3,3)
                    └─► rot6d_to_rotmat + rotmat_to_aa
                          ├─► global_orient (1, 1, 3)
                          ├─► body_pose     (1, 23, 3)
                          ├─► pred_shape    (1, 10)
                          └─► pred_cam      (1, 3)
```

## 输入

| 名称  | 形状           | 类型    | 说明 |
|-------|----------------|---------|------|
| image | (1, 3, 224, 224) | float32 | 归一化后的 RGB 图像，batch 固定为 1 |

**预处理（推理前必须执行）：**

1. 根据人体检测框裁剪并缩放至 224×224
2. 归一化：
   - mean = [123.675, 116.28, 103.53]
   - std  = [58.395, 57.12, 57.375]
   - 通道顺序：RGB

```python
import cv2
import numpy as np

img = cv2.cvtColor(cv2.imread(path), cv2.COLOR_BGR2RGB)
img = cv2.resize(img, (224, 224)).astype(np.float32)
mean = np.array([123.675, 116.28, 103.53])
std  = np.array([58.395,  57.12,  57.375])
img  = (img - mean) / std
img  = img.transpose(2, 0, 1)[None]  # (1, 3, 224, 224)
```

## 输出

| 名称          | 形状      | 类型    | 说明 |
|---------------|-----------|---------|------|
| global_orient | (1, 1, 3) | float32 | 全局朝向轴角，可直接输入 SMPL |
| body_pose     | (1, 23, 3)| float32 | 23 个身体关节轴角，可直接输入 SMPL |
| pred_shape    | (1, 10)   | float32 | SMPL 形状参数 (betas) |
| pred_cam      | (1, 3)    | float32 | 弱透视相机参数 [scale, tx, ty] |

**pred_cam 含义：**
- `pred_cam[:, 0]`：缩放因子 s
- `pred_cam[:, 1]`：水平平移 tx
- `pred_cam[:, 2]`：垂直平移 ty
- 投影公式：`u = s * X + tx`，`v = s * Y + ty`

## ONNX 推理示例

```python
import numpy as np
import onnxruntime as ort

sess = ort.InferenceSession('spin_full.onnx', providers=['CPUExecutionProvider'])

# img: (1, 3, 224, 224) float32，已完成预处理
global_orient, body_pose, pred_shape, pred_cam = sess.run(None, {'image': img})

print(global_orient.shape)  # (1, 1, 3)
print(body_pose.shape)      # (1, 23, 3)
print(pred_shape.shape)     # (1, 10)
print(pred_cam.shape)       # (1, 3)
```

## 文件说明

| 文件 | 大小 | 说明 |
|------|------|------|
| `spin_full.onnx` | ~103 MB | 权重内嵌单文件，opset 13 |

## 精度验证结果

导出时与 PyTorch 原始模型对比（相同输入，CPU float32）：

| 输出 | 最大绝对误差 | 结论 |
|------|-------------|------|
| global_orient | < 1e-06 | PASS |
| body_pose     | < 1e-06 | PASS |
| pred_shape    | 8.34e-07 | PASS |
| pred_cam      | 9.69e-08 | PASS |

端到端（spin_full.onnx + smpl_with_betas.onnx）与 PyTorch 对比：

| 输出 | 最大绝对误差 | 结论 |
|------|-------------|------|
| vertices | 3.58e-07 | PASS |
| joints   | 1.19e-07 | PASS |

## 注意事项

- batch size 固定为 1
- ONNX opset 版本：13
- 输出轴角格式可直接对接 `smpl_with_betas.onnx`
