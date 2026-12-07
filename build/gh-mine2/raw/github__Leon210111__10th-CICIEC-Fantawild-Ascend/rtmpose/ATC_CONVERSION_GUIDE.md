# ATC 模型转换命令

## 配置说明

- **SOC版本**: Ascend310B1（根据你的设备修改）
- **输入格式**: NV12 (YUV420SP)
- **AIPP**: 自动完成色彩转换和归一化

---

## 1. YOLOX-M 检测器 (640x640)

```bash
atc \
    --framework=5 \
    --model=models/onnx/demo/yolox_m_8xb8-300e_humanart-c2c7a14a.onnx \
    --output=models/om_aipp/yolox_m_640x640_aipp \
    --soc_version=Ascend310B1 \
    --input_shape="images:1,3,640,640" \
    --insert_op_conf=models/aipp_cfg/yolox_m_640x640_aipp.cfg \
    2>&1 | tee models/om_aipp/yolox_conversion.log
```

**说明**:
- 输入名称: `images`
- 输入尺寸: 1x3x640x640
- 归一化: 无（YOLOX 不需要归一化）
- 输出: 检测框 + 类别分数

---

## 2. RTMPose-M 姿态估计 (256x192)

```bash
atc \
    --framework=5 \
    --model=models/onnx/demo/rtmpose-m_simcc-body7_pt-body7_420e-256x192-e48f03d0_20230504.onnx \
    --output=models/om_aipp/rtmpose_m_256x192_aipp \
    --soc_version=Ascend310B1 \
    --input_shape="input:1,3,192,256" \
    --insert_op_conf=models/aipp_cfg/rtmpose_m_256x192_aipp.cfg \
    2>&1 | tee models/om_aipp/rtmpose_conversion.log
```

**说明**:
- 输入名称: `input`
- 输入尺寸: 1x3x192x256 (注意是 W x H)
- 归一化: ImageNet (mean=[123.675, 116.28, 103.53], std=[58.395, 57.12, 57.375])
- 输出: SimCC 格式关键点

---

## 3. RTMW-DW-X-L Wholebody (256x192)

```bash
atc \
    --framework=5 \
    --model=models/onnx/demo/rtmw-dw-x-l_simcc-cocktail14_270e-256x192_20231122.onnx \
    --output=models/om_aipp/rtmw_dw_x_l_256x192_aipp \
    --soc_version=Ascend310B1 \
    --input_shape="input:1,3,192,256" \
    --insert_op_conf=models/aipp_cfg/rtmw_dw_x_l_256x192_aipp.cfg \
    2>&1 | tee models/om_aipp/rtmw_conversion.log
```

**说明**:
- 输入名称: `input`
- 输入尺寸: 1x3x192x256 (注意是 W x H)
- 归一化: ImageNet (mean=[123.675, 116.28, 103.53], std=[58.395, 57.12, 57.375])
- 输出: SimCC 格式关键点（Wholebody 133个关键点）

---

## 一键转换脚本

```bash
cd /home/HwHiAiUser/nvme/ai_development/rtmpose
./convert_models.sh
```

或者手动执行：

```bash
# 创建输出目录
mkdir -p models/om_aipp

# 转换所有模型
bash convert_models.sh
```

---

## 验证转换结果

```bash
# 检查生成的模型文件
ls -lh models/om_aipp/*.om

# 查看转换日志
cat models/om_aipp/yolox_conversion.log
cat models/om_aipp/rtmpose_conversion.log
cat models/om_aipp/rtmw_conversion.log
```

---

## 常见问题

### 1. 如何确定输入名称？

使用 Netron 查看 ONNX 模型：
```bash
# 在浏览器中打开 https://netron.app/
# 上传 ONNX 文件，查看输入节点名称
```

或使用 Python：
```python
import onnx
model = onnx.load("model.onnx")
print("Input name:", model.graph.input[0].name)
print("Input shape:", [d.dim_value for d in model.graph.input[0].type.tensor_type.shape.dim])
```

### 2. 如何修改 SOC 版本？

根据你的设备修改 `--soc_version` 参数：
- Ascend310: `Ascend310`
- Ascend310P3: `Ascend310P3`
- Ascend310B1: `Ascend310B1`
- Ascend910: `Ascend910`

### 3. 转换失败怎么办？

1. 检查 ONNX 模型是否存在
2. 检查 AIPP 配置文件是否存在
3. 查看转换日志中的错误信息
4. 确认 ATC 工具版本与 CANN 版本匹配

### 4. 如何验证 AIPP 配置是否正确？

转换后使用 `omg` 工具查看模型信息：
```bash
omg --model models/om_aipp/yolox_m_640x640_aipp.om --print_model
```

---

## 性能优化建议

1. **动态 Batch**: 如果需要支持不同 batch size，使用 `--dynamic_batch_size`
2. **动态分辨率**: 如果需要支持不同输入尺寸，使用 `--dynamic_image_size`
3. **精度模式**: 默认使用 FP16，如需 INT8 量化，添加 `--precision_mode`

---

## 下一步

转换完成后，使用新的引擎测试：

```python
from src.engines import Body, draw_skeleton
import cv2

body = Body(
    det='models/om_aipp/yolox_m_640x640_aipp.om',
    det_input_size=(640, 640),
    pose='models/om_aipp/rtmpose_m_256x192_aipp.om',
    pose_input_size=(256, 192)
)

img = cv2.imread('test.jpg')
keypoints, scores = body(img)
img_show = draw_skeleton(img, keypoints, scores, kpt_thr=0.4)
cv2.imwrite('result.jpg', img_show)
body.release()
```
