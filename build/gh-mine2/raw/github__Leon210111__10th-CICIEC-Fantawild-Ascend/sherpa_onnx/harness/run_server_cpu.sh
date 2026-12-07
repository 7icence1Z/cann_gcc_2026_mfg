#!/bin/bash
# Task 4: CPU Streaming WebSocket ASR Server
# Uses sherpa-onnx-online-websocket-server + zipformer transducer int8

SHERPA_BUILD=/home/HwHiAiUser/nvme/ai_development/sherpa_onnx/demo/sherpa-onnx-lib/build
MODEL_DIR=/home/HwHiAiUser/nvme/ai_development/sherpa_onnx/sherpa-onnx-streaming-zipformer-zh-14M-2023-02-23

export LD_LIBRARY_PATH=$SHERPA_BUILD/lib:$SHERPA_BUILD/_deps/onnxruntime-src/lib:/usr/local/Ascend/ascend-toolkit/latest/lib64

$SHERPA_BUILD/bin/sherpa-onnx-online-websocket-server \
  --port=6006 \
  --num-work-threads=2 \
  --tokens=$MODEL_DIR/tokens.txt \
  --encoder=$MODEL_DIR/encoder-epoch-99-avg-1.int8.onnx \
  --decoder=$MODEL_DIR/decoder-epoch-99-avg-1.int8.onnx \
  --joiner=$MODEL_DIR/joiner-epoch-99-avg-1.int8.onnx \
  --provider=cpu
