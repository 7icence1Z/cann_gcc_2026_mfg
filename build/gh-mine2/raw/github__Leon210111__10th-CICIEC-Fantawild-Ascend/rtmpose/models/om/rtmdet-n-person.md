`# RTMDet-n Person ONNX 模型说明

## 模型简介

RTMDet-n 轻量级人体检测模型，输出人体检测框，可直接对接 SPIN 姿态估计模型。

- 模型文件：`rtmdet-n-person.onnx`
- ONNX opset：11
- 检测类别：person（单类）

## 输入

| 名称  | 形状           | 类型    | 说明 |
|-------|----------------|---------|------|
| input | (1, 3, 320, 320) | float32 | 归一化后的 RGB 图像，NCHW 格式 |

**预处理：**

1. resize 到 320×320（letterbox 保持宽高比，padding 值为 114）
2. BGR → RGB
3. 归一化：除以 255.0
4. HWC → CHW，增加 batch 维度

```python
import cv2
import numpy as np

def preprocess(img_bgr, size=320):
    h, w = img_bgr.shape[:2]
    scale = size / max(h, w)
    nh, nw = int(h * scale), int(w * scale)
    resized = cv2.resize(img_bgr, (nw, nh))
    canvas = np.full((size, size, 3), 114, dtype=np.uint8)
    canvas[:nh, :nw] = resized
    rgb = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    return rgb.transpose(2, 0, 1)[None], scale  # (1,3,320,320), scale
```

## 输出

| 名称   | 形状        | 类型    | 说明 |
|--------|-------------|---------|------|
| dets   | (1, 60, 5)  | float32 | 检测框，最多 60 个，每个为 [x1, y1, x2, y2, score] |
| labels | (1, 60)     | int64   | 类别 ID（0 = person） |

- 坐标为 320×320 输入空间下的像素坐标
- 无效框（未检测到）score 接近 0，通常按置信度阈值过滤

**后处理：**

```python
def postprocess(dets, labels, scale, conf_thres=0.3):
    boxes = dets[0]          # (60, 5)
    cls   = labels[0]        # (60,)
    mask  = (boxes[:, 4] > conf_thres) & (cls == 0)
    boxes = boxes[mask]
    # 映射回原图坐标
    boxes[:, :4] /= scale
    return boxes  # [x1, y1, x2, y2, score]
```

## 推理示例

```python
import onnxruntime as ort

sess = ort.InferenceSession('rtmdet-n-person.onnx', providers=['CPUExecutionProvider'])
inp, scale = preprocess(img_bgr)
dets, labels = sess.run(None, {'input': inp})
boxes = postprocess(dets, labels, scale)
```

## 与 SPIN 对接

```python
for box in boxes:
    x1, y1, x2, y2, score = box
    crop = img_bgr[int(y1):int(y2), int(x1):int(x2)]
    crop = cv2.resize(crop, (224, 224))
    # 送入 SPIN AIPP 预处理 → spin_full.onnx
```

## 文件说明

| 文件 | 大小 | 说明 |
|------|------|------|
| `rtmdet-n-person.onnx` | ~3 MB | 单文件，opset 11 |
