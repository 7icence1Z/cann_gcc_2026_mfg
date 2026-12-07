# SMPL with Betas ONNX 模型说明

## 模型简介

基于 nosmpl 库导出的 SMPL body model，接受轴角姿态参数和形状参数，输出 3D 顶点、关节点坐标和面片索引。与 `spin_full.onnx` 输出直接对接。

- 原始框架：nosmpl-1.1
- SMPL 模型文件：`SMPL_NEUTRAL.pkl`
- 形状参数维度：10（截取前 10 个形状基）

## 网络结构

```
global_orient (1,1,3) ─┐
body_pose    (1,23,3) ─┼─► 轴角 → 旋转矩阵 → LBS
betas        (1,10)   ─┘
                          ├─► vertices (1, 6890, 3)
                          ├─► joints   (1, 45, 3)
                          └─► faces    (13776, 3)
```

## 输入

| 名称          | 形状       | 类型    | 说明 |
|---------------|------------|---------|------|
| global_orient | (1, 1, 3)  | float32 | 全局朝向轴角，对接 spin_full.onnx 的 global_orient 输出 |
| body          | (1, 23, 3) | float32 | 23 个身体关节轴角，对接 spin_full.onnx 的 body_pose 输出 |
| betas         | (1, 10)    | float32 | SMPL 形状参数，对接 spin_full.onnx 的 pred_shape 输出 |

## 输出

| 名称     | 形状          | 类型    | 说明 |
|----------|---------------|---------|------|
| vertices | (1, 6890, 3)  | float32 | SMPL 网格顶点坐标，单位：米 |
| joints   | (1, 45, 3)    | float32 | 关节点坐标（24 个 SMPL 关节 + 21 个额外关节） |
| faces    | (13776, 3)    | int64   | 网格面片索引，固定不变 |

## ONNX 推理示例

```python
import numpy as np
import onnxruntime as ort

spin_sess = ort.InferenceSession('spin_full.onnx',          providers=['CPUExecutionProvider'])
smpl_sess = ort.InferenceSession('smpl_with_betas.onnx',    providers=['CPUExecutionProvider'])

# stage 1: SPIN
global_orient, body_pose, pred_shape, pred_cam = spin_sess.run(
    None, {'image': img})

# stage 2: SMPL
vertices, joints, faces = smpl_sess.run(None, {
    'global_orient': global_orient,
    'body':          body_pose,
    'betas':         pred_shape,
})

print(vertices.shape)  # (1, 6890, 3)
print(joints.shape)    # (1, 45, 3)
```

## 文件说明

| 文件 | 大小 | 说明 |
|------|------|------|
| `smpl_with_betas.onnx` | ~20 MB | 权重内嵌单文件，opset 13 |

## 精度验证结果

导出时与 nosmpl PyTorch 原始模型对比（相同输入，CPU float32）：

| 输出 | 最大绝对误差 | 结论 |
|------|-------------|------|
| vertices | 2.98e-08 | PASS |
| joints   | 5.96e-08 | PASS |

端到端（spin_full.onnx + smpl_with_betas.onnx）与 PyTorch 对比：

| 输出 | 最大绝对误差 | 结论 |
|------|-------------|------|
| vertices | 3.58e-07 | PASS |
| joints   | 1.19e-07 | PASS |

## 注意事项

- batch size 固定为 1
- ONNX opset 版本：13
- `joints` 输出前 24 个为标准 SMPL 关节，后 21 个为额外关节点
- `faces` 为常量输出，每次推理结果相同
