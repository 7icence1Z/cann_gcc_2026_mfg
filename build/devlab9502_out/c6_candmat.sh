#!/bin/bash
# candidate-only matrix slice (60 shapes, list order = m{K{ns{rs)
R=/workspace/run_9502
L=$R/logs/c6cells
BIN=$R/bin/driver3
I=$R/inst/v2600c6c/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
CANNLIB=/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$CANNLIB
ST=$1; CN=$2
IDX=0
for MM in 2048 4096; do for KK in 32 16; do for NN in 512 1024 1536 2048 4096; do for RR in 0.1 0.126 2.0; do
  if [ $IDX -ge $ST ] && [ $IDX -lt $((ST+CN)) ]; then
    FX=$R/fix/c6m${MM}k${KK}n${NN}r${RR}
    F=$L/c1_v2600c6c_m${MM}k${KK}n${NN}r${RR}.log
    timeout -k 3 20 $BIN $MM $KK $NN 2 $RR 20 $FX fp32 0 > $F 2>&1
    echo "RD1 m=$MM K=$KK n=$NN r=$RR tag=v2600c6c rc=$? $(grep -E '^RUN' $F) $(grep -E '^TIMING' $F)"
  fi
  IDX=$((IDX+1))
done; done; done; done
echo MAT_DONE $ST $CN
