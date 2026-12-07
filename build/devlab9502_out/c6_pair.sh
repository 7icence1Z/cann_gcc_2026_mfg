#!/bin/bash
# one fixture, both tags, single process at a time
M=$1; K=$2; N=$3; R=$4; RD=$5
R_=/workspace/run_9502
L=$R_/logs/c6cells
BIN=$R_/bin/driver3
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
CANNLIB=/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64
FX=$R_/fix/c6m${M}k${K}n${N}r${R}
if [ ! -f $FX/ref.bin ]; then echo "MISSING $FX"; exit 9; fi
for TAG in v2571yub v2600c6c; do
  I=$R_/inst/$TAG/install/vendors/customize
  export ASCEND_CUSTOM_OPP_PATH=$I
  export LD_LIBRARY_PATH=$I/op_api/lib:$CANNLIB
  F=$L/r${RD}_${TAG}_m${M}k${K}n${N}r${R}.log
  timeout -k 2 6 $BIN $M $K $N 2 $R 20 $FX fp32 0 > $F 2>&1
  RCV=$?
  echo "RD$RD m=$M K=$K n=$N r=$R tag=$TAG rc=$RCV $(grep -E '^RUN' $F) $(grep -E '^TIMING' $F)"
done
echo PAIR_DONE
