#!/bin/bash
echo "== npu-smi info =="
npu-smi info 2>&1 | head -30
echo "== health =="
npu-smi info -t health -i 2 2>&1 | head -10
echo "== reset =="
npu-smi set -t reset -i 2 -c 0 -y 2>&1 | head -10
sleep 3
npu-smi info 2>&1 | sed -n '12,20p'
