#!/bin/bash
# bench_fix.sh <tag> -- uniform-cloud fixtures (G=0), r=0.126 sparse / 2.0 dense, real host tiling
set +e
R=/workspace/run_9502
TAG=$1
REP=$R/reports/bench9
mkdir -p $REP
PY=/usr/local/python3.12.16/bin/python3
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=$R/inst/$TAG/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
echo "=== TAG $TAG ==="
CELLS="
c1 75 32 65 3 1.0 1 1 0 0 fp32 15
c2 40 8 4097 2 0.126 2 2 0 0 fp32 15
c2b 40 8 4097 2 0.126 2 1 0 0 fp32 15
c8 40 8 4097 2 0.126 1 2 0 0 fp16 15
c3 346 64 16385 2 0.126 1 1 0 0 fp16 5
c4 2048 64 20480 2 0.126 1 1 0 0 fp32 5
c4d 2048 64 20480 2 2.0 1 1 0 0 fp32 5
c5 5120 64 61440 3 0.126 1 1 0 0 fp16 5
c6 4096 32 8192 2 0.126 1 1 0 0 fp32 5
c6d 4096 32 8192 2 2.0 1 1 0 0 fp32 5
"
while read -r N M K NN D RR BX BY IG GG DT RP; do
  [ -z "$N" ] && continue
  B=$REP/$N
  if [ ! -f "$B/ref.bin" ]; then
    mkdir -p $B
    $PY $R/oracle_int.py $M $K $NN $D $RR $B $DT $BX $BY $IG batch $GG > $B/gen.log 2>&1
  fi
  echo "### $N m=$M K=$K n=$NN D=$D r=$RR bx=$BX by=$BY $DT reps=$RP"
  grep ORACLE $B/gen.log | head -1
  timeout 1200 $R/bin/driver3 $M $K $NN $D $RR $RP $B $DT $IG 2>&1 | grep -E '^RUN|^TIMING|^MM' | head -3
done <<< "$CELLS"
echo "=== DONE $TAG ==="
