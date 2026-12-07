import cv2
import numpy as np
import onnxruntime as ort

# ---------------------- 1. 配置参数 ----------------------
IMG_PATH = 'assets/tests/own/test1_ref_frame00.jpg'
MODEL_PATH = 'models/om/rtmdet-n-person.onnx'
INPUT_SIZE = 320
SCORE_THRESH = 0.3
PERSON_CLASS_ID = 0  # COCO数据集中 person 类别 ID 为 0

# ---------------------- 2. 读取并检查图片 ----------------------
img = cv2.imread(IMG_PATH)
if img is None:
    raise FileNotFoundError(f"无法找到图片: {IMG_PATH}")
print(f"[1/7] 原始图片 shape: {img.shape} (H, W, C)")

# ---------------------- 3. 图片缩放与填充 (Letterbox) ----------------------
# 计算缩放比例（保持宽高比）
h_ori, w_ori = img.shape[:2]
scale = INPUT_SIZE / max(h_ori, w_ori)
h_new, w_new = int(h_ori * scale), int(w_ori * scale)

# 创建 320x320 的画布，填充值为 114（YOLO系列常用填充值）
canvas = np.full((INPUT_SIZE, INPUT_SIZE, 3), 114, dtype=np.uint8)
# 将缩放后的图片贴到画布左上角
canvas[:h_new, :w_new] = cv2.resize(img, (w_new, h_new))
print(f"[2/7] 缩放后图片 shape: {canvas.shape} (H, W, C)")

# ---------------------- 4. 模型预处理 ----------------------
# BGR -> RGB
img_rgb = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)
# 归一化: 0~255 -> 0.0~1.0
img_norm = img_rgb.astype(np.float32) / 255.0
# 维度变换: HWC -> CHW -> NCHW (增加 batch 维度)
input_tensor = img_norm.transpose(2, 0, 1)[None]  # [1, 3, 320, 320]
print(f"[3/7] 模型输入 tensor shape: {input_tensor.shape}, dtype: {input_tensor.dtype}")

# ---------------------- 5. 加载 ONNX 模型 ----------------------
print(f"[4/7] 正在加载 ONNX 模型: {MODEL_PATH} ...")
sess = ort.InferenceSession(
    MODEL_PATH,
    providers=['CPUExecutionProvider']  # 强制使用 CPU 推理
)
input_name = sess.get_inputs()[0].name
print(f"[5/7] 模型加载成功! 输入节点名: {input_name}")

# ---------------------- 6. 执行推理 ----------------------
print("[6/7] 正在执行推理 ...")
dets, labels = sess.run(None, {input_name: input_tensor})
print(f"[7/7] 推理完成!")
print(f"  - 检测框输出 shape: {dets.shape}")
print(f"  - 类别输出 shape: {labels.shape}")

# ---------------------- 7. 后处理与结果打印 ----------------------
# 过滤: 置信度 > 阈值 且 类别为 person
mask = (dets[0, :, 4] > SCORE_THRESH) & (labels[0] == PERSON_CLASS_ID)
filtered_boxes = dets[0][mask]

# 坐标还原回原始图片尺寸 (除以 scale)
print(f"\n检测到 {len(filtered_boxes)} 个 person (置信度 > {SCORE_THRESH}):")
for idx, box in enumerate(filtered_boxes):
    score = box[4]
    # box 格式: [x1, y1, x2, y2, score]
    x1, y1, x2, y2 = box[:4] / scale
    print(f"  [{idx+1}] score={score:.3f} | box=({x1:.1f}, {y1:.1f}, {x2:.1f}, {y2:.1f})")


