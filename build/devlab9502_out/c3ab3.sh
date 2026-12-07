#!/bin/bash
# c3 A/B 干净版：同一时间窗内逐 fixture 交错跑 base / vec 两个 tag
R=/workspace/run_9502
L=$R/logs/c3ab
mkdir -p $L
echo "== ab3 start $(date +%H:%M:%S)" > $L/ab3.progress
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
CANNLIB=/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64

run_one() {
  local I=$R/inst/$1/install/vendors/customize
  export ASCEND_CUSTOM_OPP_PATH=$I
  export LD_LIBRARY_PATH=$I/op_api/lib:$CANNLIB
  local F=$L/ab3_$1_n$2_r$3_$4.log
  timeout 300 $R/bin/driver3 346 64 $2 2 $3 20 $R/fix/c3m346n$2r$3 fp16 0 > $F 2>&1
  local rc=$?
  echo "$1 n=$2 r=$3 round=$4 rc=$rc :: $(grep -E '^RUN' $F)" >> $L/ab3.progress
  echo "$1 n=$2 r=$3 round=$4 :: $(grep -E '^TIMING' $F)" >> $L/ab3.progress
}

for RD in 1 2; do
  for NN in 8192 16384; do
    for RR in 0.1 0.126 2.0; do
      run_one v2571yub $NN $RR $RD
      run_one v2597c3  $NN $RR $RD
    done
  done
done
echo "== ab3 done $(date +%H:%M:%S)" >> $L/ab3.progress
npu-smi info > $L/health3.txt 2>&1
