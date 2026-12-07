#!/bin/bash
# bench8.sh <tag> [reps] -- 8 judge proxies + 3 sparse variants on 910B2 via real host tiling
set +e
R=/workspace/run_9502
TAG=$1
REPS=${2:-5}
REP=$R/reports/bench8
mkdir -p $REP
PY=/usr/local/python3.12.16/bin/python3
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=$R/inst/$TAG/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
echo "=== TAG $TAG reps=$REPS ==="
CELLS="
c1 75 32 65 3 1.0 1 1 0 10 fp32
c2 40 8 4097 2 1.0 2 2 0 10 fp32
c8 40 8 4097 2 1.0 1 2 0 10 fp16
c3 346 64 16385 2 1.0 1 1 0 10 fp16
c4 2048 64 20480 2 1.0 1 1 0 10 fp32
c5 5120 64 61440 3 1.0 1 1 0 10 fp16
c6 4096 32 8192 2 1.0 1 1 0 10 fp32
c4s 2048 64 20480 2 0.1 1 1 0 10 fp32
c5s 5120 64 61440 3 0.1 1 1 0 10 fp16
c6s 4096 32 8192 2 0.1 1 1 0 10 fp32
"
while read -r N M K NN D RR BX BY IG GG DT; do
  [ -z "$N" ] && continue
  B=$REP/$N
  if [ ! -f "$B/ref.bin" ]; then
    mkdir -p $B
    $PY $R/oracle_int.py $M $K $NN $D $RR $B $DT $BX $BY $IG batch $GG > $B/gen.log 2>&1
  fi
  echo "### $N m=$M K=$K n=$NN D=$D r=$RR bx=$BX by=$BY $DT"
  grep ORACLE $B/gen.log | head -1
  timeout 1200 $R/bin/driver3 $M $K $NN $D $RR $REPS $B $DT $IG 2>&1 | grep -E '^RUN|^TIMING|^MM' | head -4
done <<< "$CELLS"
