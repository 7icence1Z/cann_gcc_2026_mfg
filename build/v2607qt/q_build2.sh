#!/bin/bash
# 顺序编译两个归因探针 tag（产物只用于计时，不交付）
R=/workspace/run_9502
for T in p1 p2; do
  bash $R/build.sh $R/src_v2607$T v2607$T > $R/logs/b$T.log 2>&1
  echo "rc_$T=$?"
done
echo PROBEBUILD_DONE
