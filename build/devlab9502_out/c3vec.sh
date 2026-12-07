#!/bin/bash
# c3 A/B —— 新包一侧：构建 v2597c3，在同 6 个 fixture 上跑 driver3
R=/workspace/run_9502
L=$R/logs/c3ab
mkdir -p $L
echo "start $(date +%H:%M:%S)" >> $L/vec.progress
bash $R/build.sh $R/src_v2597 v2597c3 > $L/build_v2597.out 2>&1
echo "build rc=$? $(date +%H:%M:%S)" >> $L/vec.progress
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
I=$R/inst/v2597c3/install/vendors/customize
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64:$LD_LIBRARY_PATH
for NN in 8192 16384; do
  for RR in 0.1 0.126 2.0; do
    FX=$R/fix/c3m346n${NN}r${RR}
    $R/bin/driver3 346 64 $NN 2 $RR 20 $FX fp16 0 > $L/vec_n${NN}_r${RR}.log 2>&1
    echo "vec n=$NN r=$RR :: $(grep -E '^RUN' $L/vec_n${NN}_r${RR}.log)" >> $L/vec.progress
    echo "vec n=$NN r=$RR :: $(grep -E '^TIMING' $L/vec_n${NN}_r${RR}.log)" >> $L/vec.progress
  done
done
echo "done $(date +%H:%M:%S)" >> $L/vec.progress
