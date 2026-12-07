#!/bin/bash
# c3 A/B —— 补跑 n=16384 三档（复用已装好的 v2597c3，不重建）
# 前置：先杀掉上一轮遗留的僵死 driver3（pid 11195，21 分钟前的 gx 探针，占满 AICore）
R=/workspace/run_9502
L=$R/logs/c3ab
mkdir -p $L
echo "restart $(date +%H:%M:%S) (kill stale)" >> $L/vec.progress
for P in $(ps -eo pid,cmd | grep -E 'bin/driver3' | grep -v grep | grep -v c3vec2 | awk '{print $1}'); do
  echo "kill -9 $P" >> $L/vec.progress; kill -9 $P 2>/dev/null
done
sleep 5
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
I=$R/inst/v2597c3/install/vendors/customize
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64:$LD_LIBRARY_PATH
for RR in 0.1 0.126 2.0; do
  NN=16384
  FX=$R/fix/c3m346n${NN}r${RR}
  timeout 300 $R/bin/driver3 346 64 $NN 2 $RR 20 $FX fp16 0 > $L/vec_n${NN}_r${RR}.log 2>&1
  echo "vec n=$NN r=$RR rc=$? :: $(grep -E '^RUN' $L/vec_n${NN}_r${RR}.log)" >> $L/vec.progress
  echo "vec n=$NN r=$RR :: $(grep -E '^TIMING' $L/vec_n${NN}_r${RR}.log)" >> $L/vec.progress
done
echo "done2 $(date +%H:%M:%S)" >> $L/vec.progress
npu-smi info >> $L/health2.txt 2>&1
