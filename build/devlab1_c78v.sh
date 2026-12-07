#!/bin/bash
set +e
source /workspace/devlab1/env.sh
D=/workspace/devlab1/bin/devlab1_driver
echo "== c7-like m75 k8 n2048 D3 fp16"
BD=12 $D 75 8 2048 3 2.08 10 /workspace/us4/fx_c7 fp16 0 2>&1 | grep -E '^RUN|^DBGSUM' | cut -c1-100
echo "== c8-like m75 k8 n2048 D2 fp16"
BD=12 $D 75 8 2048 2 2.88 10 /workspace/us4/fx_c8 fp16 0 2>&1 | grep -E '^RUN|^DBGSUM' | cut -c1-100
