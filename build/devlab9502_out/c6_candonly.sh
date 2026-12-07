#!/bin/bash
# candidate-only run (for n=512 where parent v2571yub is broken/hangs)
M=$1; K=$2; N=$3; R=$4; RD=$5
R_=/workspace/run_9502
L=$R_/logs/c6cells
BIN=$R_/bin/driver3
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
CANNLIB=/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64
FX=$R_/fix/c6m${M}k${K}n${N}r${R}
I=$R_/inst/v2600c6c/install/vendors/customize
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$CANNLIB
F=$L/r${RD}_v2600c6c_m${M}k${K}n${N}r${R}.log
timeout -k 5 30 $BIN $M $K $N 2 $R 20 $FX fp32 0 > $F 2>&1
RCV=$?
echo "RD$RD m=$M K=$K n=$N r=$R tag=v2600c6c rc=$RCV $(grep -E '^RUN' $F) $(grep -E '^TIMING' $F)"
echo CAND_DONE
