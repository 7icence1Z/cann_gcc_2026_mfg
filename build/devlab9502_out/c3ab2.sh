#!/bin/bash
# c3 A/B 干净版：**同一台机器、同一时间窗、交错跑** base / vec 两个 tag
#   （上一轮 6 个读数是在一个僵死 driver3 占满 AICore 的情况下取的，绝对 µs 不可信；
#     本轮先杀干净再跑，且逐 fixture 交错 base→vec→base→vec 以抵消窗口漂移）
R=/workspace/run_9502
L=$R/logs/c3ab
mkdir -p $L
echo "== ab2 start $(date +%H:%M:%S)" > $L/ab2.progress
for P in $(ps -eo pid,cmd | grep -E 'bin/driver3' | grep -v grep | awk '{print $1}'); do
  kill -9 $P 2>/dev/null; echo "kill $P" >> $L/ab2.progress
done
sleep 5
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
CANNLIB=/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64

run_one() {  # $1=tag  $2=n  $3=r  $4=round
  local I=$R/inst/$1/install/vendors/customize
  export ASCEND_CUSTOM_OPP_PATH=$I
  export LD_LIBRARY_PATH=$I/op_api/lib:$CANNLIB
  local F=$L/ab2_$1_n$2_r$3_$4.log
  timeout 300 $R/bin/driver3 346 64 $2 2 $3 20 $R/fix/c3m346n$2r$3 fp16 0 > $F 2>&1
  local rc=$?
  echo "$1 n=$2 r=$3 round=$4 rc=$rc :: $(grep -E '^RUN' $F)" >> $L/ab2.progress
  echo "$1 n=$2 r=$3 round=$4 :: $(grep -E '^TIMING' $F)" >> $L/ab2.progress
}

for RD in 1 2; do
  for NN in 8192 16384; do
    for RR in 0.1 0.126 2.0; do
      run_one v2571yub $NN $RR $RD
      run_one v2597c3  $NN $RR $RD
    done
  done
done
echo "== ab2 done $(date +%H:%M:%S)" >> $L/ab2.progress
npu-smi info > $L/health3.txt 2>&1
