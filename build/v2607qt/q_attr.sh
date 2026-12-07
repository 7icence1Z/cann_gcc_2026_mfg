#!/bin/bash
# 归因三/四点：v2597c3(全) / v2607p1(无装配&落盘) / v2607p2(仅首块 x copy)
# p1、p2 预期 verify=FAIL（只用于计时）
set +e
Q=/workspace/run_9502/bin/q_pair.sh
for FX in "4096 32 2048 0.126 a32s" "4096 32 2048 2.0 a32d"; do
  set -- $FX
  bash $Q $1 $2 $3 $4 $5 v2597c3 v2607p1 2 8
  bash $Q $1 $2 $3 $4 $5 v2597c3 v2607p2 2 8
done
echo ATTR_DONE
