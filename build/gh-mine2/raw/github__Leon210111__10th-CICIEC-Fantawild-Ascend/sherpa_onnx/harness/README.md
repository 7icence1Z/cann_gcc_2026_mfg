# Sherpa-ONNX Ascend 310B1 Harness

硬件：Orange Pi AIpro 20T (Ascend 310B1)
目标：VAD → ASR → TTS 端到端推理

---

## 环境变量（所有命令前需设置）

```bash
export LD_LIBRARY_PATH=\
../demo/sherpa-onnx-lib/build/lib:\
../demo/sherpa-onnx-lib/build/_deps/onnxruntime-src/lib:\
/usr/local/Ascend/ascend-toolkit/latest/lib64
```

---

## Task 2：CPU 流式推理基线

```bash
# 编译
cd harness && bash build.sh build

# 运行（RTF ≈ 0.118）
bash build.sh run_baseline
```

---

## Task 3：VAD + NPU 分档推理

模型：`ascend-npu-sensevoicce/models/sensevoice_dymdims_4tier.om`
档位：32 / 63 / 93 / 154 帧（~2 / 4 / 5.5 / 9 秒）

```bash
conda run -n ais_env python vad_npu_infer.py \
  --om ../ascend-npu-sensevoicce/models/sensevoice_dymdims_4tier.om \
  --vad /path/to/silero_vad.onnx \
  --tokens ../ascend-npu-sensevoicce/sherpa-onnx-scripts-sense-voice/ascend-npu/tokens.txt \
  --wav /path/to/audio.wav
```

输出示例：
```
[seg 0] tier=93f  dur=4.80s  elapsed=125.9ms  RTF=0.026
         text: <|zh|><|NEUTRAL|><|Speech|><|withitn|>开放时间早上9点至下午5点。
```

### Task 3 WebSocket（NPU SenseVoice + VAD）

脚本：`servers/websocket_server_sensevoice_npu.py`（**不**覆盖 Task4 的 `servers/websocket_server.py`）。  
推理链路与 `vad_npu_infer.py` 相同；默认监听 **6007**（与 Task4 Zipformer 的 **6006** 错开）。

**依赖**：除 `vad_npu_infer.py` 所需包外，`pip install websockets`。环境建议 `conda activate ais_env`（与 Harness 文档一致）。

**启动（请在 `sherpa_onnx` 仓库根目录执行）**：

```bash
source /usr/local/Ascend/ascend-toolkit/set_env.sh   # 按你板子习惯
conda activate ais_env

cd /home/HwHiAiUser/nvme/ai_development/sherpa_onnx

python servers/websocket_server_sensevoice_npu.py \
  --host 0.0.0.0 \
  --port 6007 \
  --vad /path/to/silero_vad.onnx
```

可选参数：`--om`（默认 `ascend-npu-sensevoicce/models/sensevoice_dymdims_4tier.om`）、`--tokens`（默认 ascend-npu/tokens.txt）、`--threshold`、`--min-silence`。

**与前端约定**：连接 `ws://<板子IP>:6007`。上行发送 **二进制**：小端 **float32** PCM，单声道 **16 kHz**，按块发送；下行 **JSON**：首包 `{"type":"ready",...}`，每段识别结束 `{"type":"asr_segment","text":"...", "tier":..., ...}`。也可发文本 `{"type":"flush"}` 强制结束当前语音段。

ATC 转换命令（重新生成 4 档 om）：
```bash
cd ascend-npu-sensevoicce/models/
atc --model=./sensevoice.onnx \
    --framework=5 --host_env_os=linux --host_env_cpu=aarch64 \
    --output=sensevoice_dymdims_4tier \
    --input_format=ND \
    --input_shape="x:1,-1,560;prompt:4" \
    --dynamic_dims="32;63;93;154" \
    --soc_version=Ascend310B1
```

---

## Task 4：CPU WebSocket 流式 ASR 服务

```bash
# 启动服务（WebSocket port 6006）
cd harness && bash run_server_cpu.sh

# 测试客户端
cd demo/sherpa-onnx-lib/build
LD_LIBRARY_PATH=... ./bin/sherpa-onnx-online-websocket-client \
  --server-ip=127.0.0.1 --server-port=6006 /path/to/audio.wav
```

WebSocket 消息格式（服务端推送）：
```json
{"text": "放时间早上九点", "is_final": false}
```

---

## 双模式（前端切换：流式 Sherpa WS + 录音结束 HTTP 上传）

| 模式 | 板端进程 | 默认端口 | 说明 |
|------|----------|----------|------|
| **流式 Sherpa** | `servers/websocket_server.py` 或 `harness/run_server_cpu.sh` | **6006** | 官方 `sherpa-onnx-online-websocket-server`（Zipformer ONNX / CPU） |
| **VAD + NPU 分档（整段上传）** | `servers/asr_http_upload_server.py` | **8099** | 录音结束后 `multipart` 上传，走与 `vad_npu_infer.py` 相同 OM 推理 |

**HTTP 上传服务启动（与 Task4 并行开两个终端）**：

```bash
source /usr/local/Ascend/ascend-toolkit/set_env.sh
conda activate ais_env
pip install aiohttp

cd /home/HwHiAiUser/nvme/ai_development/sherpa_onnx

python servers/asr_http_upload_server.py \
  --host 0.0.0.0 \
  --port 8099 \
  --vad /path/to/silero_vad.onnx
```

- **上传**：`POST http://<板子IP>:8099/api/asr/npu/upload`，`multipart/form-data`，字段名 **`audio` 或 `file`**（浏览器录制的 wav/webm 等，需 `soundfile` 可读）。
- **能力说明（给前端对齐双模式）**：`GET /api/asr/capabilities`
- **存活探测**：`GET /health`

成功响应示例：

```json
{
  "ok": true,
  "mode": "npu_multipart_upload",
  "segments": [{"text": "...", "tier": 93, "duration_sec": 4.8, "elapsed_sec": 0.126, "rtf": 0.026}],
  "text": "拼接后的整段文本"
}
```

---

## Task 5：NPU WebSocket ASR 服务（待实现）

Python `websockets` + `vad_npu_infer.py`，实时麦克风输入。

---

## 性能对比

| 方案 | RTF | 说明 |
|------|-----|------|
| CPU 流式 (Task2/4) | 0.118 | zipformer transducer int8 |
| NPU dymdims (Task3) | 0.026 | SenseVoice 4档，含Python开销 |
| NPU 纯计算 | ~0.016 | ais_bench 测量 |
