#!/bin/bash
# c3 A/B —— 基线一侧：构建 v2571yub，生成 6 个 c3 形态 fixture，逐个跑 driver3
R=/workspace/run_9502
L=$R/logs/c3ab
mkdir -p $L
echo "start $(date +%H:%M:%S)" >> $L/base.progress
bash $R/build.sh $R/src_v2571 v2571yub > $L/build_v2571.out 2>&1
echo "build rc=$? $(date +%H:%M:%S)" >> $L/base.progress
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
I=$R/inst/v2571yub/install/vendors/customize
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64:$LD_LIBRARY_PATH
for NN in 8192 16384; do
  for RR in 0.1 0.126 2.0; do
    FX=$R/fix/c3m346n${NN}r${RR}
    mkdir -p $FX
    python3 $R/oracle_s.py 346 64 $NN 2 $RR $FX fp16 1 1 0 all 10 1 >> $L/fix.log 2>&1
    $R/bin/driver3 346 64 $NN 2 $RR 20 $FX fp16 0 > $L/base_n${NN}_r${RR}.log 2>&1
    echo "base n=$NN r=$RR :: $(grep -E '^RUN' $L/base_n${NN}_r${RR}.log)" >> $L/base.progress
    echo "base n=$NN r=$RR :: $(grep -E '^TIMING' $L/base_n${NN}_r${RR}.log)" >> $L/base.progress
  done
done
echo "done $(date +%H:%M:%S)" >> $L/base.progress
