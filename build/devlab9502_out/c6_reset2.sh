#!/bin/bash
echo y | npu-smi set -t reset -i 2 -c 0 -m 1 2>&1 | tail -8
sleep 8
echo "-- health --"
npu-smi info -t health -i 2 2>&1 | sed -n '1,14p'
echo "-- mem --"
npu-smi info 2>&1 | sed -n '12,20p'
