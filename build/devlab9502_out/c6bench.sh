#!/bin/bash
# c6cells A/B bench (HiDevLab 910B2; native topology 48 AIV wide / 20 AIV non-wide)
# usage: c6bench.sh gen | chunk <round> <start> <count> | r01 <round> <start> <count>
R=/workspace/run_9502
L=$R/logs/c6cells
BIN=$R/bin/driver3
mkdir -p $L
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
CANNLIB=/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64
NS="512 1024 1536 2048 4096"
MS="2048 4096"
KS="32 16"
RS="0.1 0.126 2.0"

mklist() {
  : > $L/fixlist.txt
  for MM in $MS; do for KK in $KS; do for NN in $NS; do for RR in $RS; do
    echo "$MM $KK $NN $RR" >> $L/fixlist.txt
  done; done; done; done
}

mklist01() {
  : > $L/fixlist01.txt
  for MM in $MS; do for KK in $KS; do for NN in $NS; do
    echo "$MM $KK $NN 0.1" >> $L/fixlist01.txt
  done; done; done
}

runit() {  # fixture args: m K n r ; round tag
  local MM=$1 KK=$2 NN=$3 RR=$4 RD=$5 TAG=$6
  local FX=$R/fix/c6m${MM}k${KK}n${NN}r${RR}
  local I=$R/inst/$TAG/install/vendors/customize
  local F=$L/r${RD}_${TAG}_m${MM}k${KK}n${NN}r${RR}.log
  export ASCEND_CUSTOM_OPP_PATH=$I
  export LD_LIBRARY_PATH=$I/op_api/lib:$CANNLIB
  timeout -k 5 120 $BIN $MM $KK $NN 2 $RR 20 $FX fp32 0 > $F 2>&1
  local RCV=$?
  echo "RD$RD m=$MM K=$KK n=$NN r=$RR tag=$TAG rc=$RCV $(grep -E '^RUN' $F) $(grep -E '^TIMING' $F)"
}

if [ "$1" = "gen" ]; then
  echo "== gen start $(date +%H:%M:%S)" > $L/gen.progress
  for MM in $MS; do for KK in $KS; do for NN in $NS; do for RR in $RS; do
    FX=$R/fix/c6m${MM}k${KK}n${NN}r${RR}
    mkdir -p $FX
    if [ -f $FX/ref.bin ]; then continue; fi
    python3 $R/oracle_gen.py $MM $KK $NN 2 $RR $FX fp32 1 1 0 batch >> $L/gen.progress 2>&1
  done; done; done; done
  echo "== gen done $(date +%H:%M:%S)" >> $L/gen.progress
  exit 0
fi

MODE=$1; RD=$2; ST=$3; CN=$4
if [ "$MODE" = "chunk" ]; then LS=$L/fixlist.txt; mklist
elif [ "$MODE" = "r01" ]; then LS=$L/fixlist01.txt; mklist01
else echo "usage: c6bench.sh gen | chunk <rd> <start> <count> | r01 <rd> <start> <count>"; exit 2; fi

IDX=0
while read -r MM KK NN RR; do
  if [ $IDX -ge $ST ] && [ $IDX -lt $((ST+CN)) ]; then
    runit $MM $KK $NN $RR $RD v2571yub
    runit $MM $KK $NN $RR $RD v2600c6c
  fi
  IDX=$((IDX+1))
done < $LS
echo "chunk done rd=$RD start=$ST count=$CN $(date +%H:%M:%S)"
