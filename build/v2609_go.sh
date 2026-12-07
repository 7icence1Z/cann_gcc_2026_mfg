#!/bin/bash
# [v2609] devlab 侧通用工具：gen / build / run / all
#   gen   <fixname> <m> <K> <n> <D> <r> <fp16|fp32> <G>      G>0 = 整数格点 [0,G)，G<=0 = 均匀浮点 [0,10)
#   build <tag>                                              src 在 /tmp/bench_c3_v2609/<tag>
#   run   <tag> <fixname> <reps>
#   all   <taglist> <fixlist> <reps>                         逐 tag 逐 fixture 交错
set +e
R=/workspace/run_9502
S=/tmp/bench_c3_v2609
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
PY=/usr/local/python3.12.16/bin/python3
mkdir -p $S/fix $S/logs

gen() {
  local NM=$1 MM=$2 KK=$3 NN=$4 DD=$5 RR=$6 DT=$7 GG=$8
  local B=$S/fix/$NM
  if [ -f "$B/ref.bin" ]; then echo "FIX $NM exists"; return 0; fi
  mkdir -p $B
  $PY $R/oracle_int.py $MM $KK $NN $DD $RR $B $DT 1 1 0 batch $GG > $B/gen.log 2>&1
  echo "$MM $KK $NN $DD $RR $DT" > $B/shape.txt
  echo "GEN $NM rc=$? $(grep -i 'ORACLE' $B/gen.log)"
}

build() {
  local TAG=$1
  local P=$S/logs/build_$TAG.progress
  echo "=== build $TAG $(date +%H:%M:%S)" > $P
  bash $R/build.sh $S/$TAG v2609$TAG >> $P 2>&1
  echo "BUILD_RC=$?" >> $P
  tail -3 $P
}

srcenv() {
  local I=$R/inst/$1/install/vendors/customize
  source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
  source $I/bin/set_env.bash 2>/dev/null
  export ASCEND_CUSTOM_OPP_PATH=$I
  export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
}

run1() {
  local TAG=$1 NM=$2 REPS=${3:-3}
  local B=$S/fix/$NM
  [ -d "$B" ] || { echo "NOFIX $NM"; return 1; }
  srcenv $TAG
  read -r MM KK NN DD RR DT < $B/shape.txt
  local O=$S/logs/run_${TAG}_${NM}.log
  timeout 90 $R/bin/driver3 $MM $KK $NN $DD $RR $REPS $B $DT 0 > $O 2>&1
  local RC=$?
  echo "$TAG $NM reps=$REPS rc=$RC $(grep -E '^RUN' $O) $(grep -E '^TIMING' $O)"
}

case "$1" in
  gen)   shift; gen "$@" ;;
  build) shift; build "$@" ;;
  run)   shift; run1 "$@" ;;
  all)
    shift
    TAGS=$1; FIXS=$2; REPS=${3:-3}
    for RD in 1 2; do
      for NM in $FIXS; do
        for TAG in $TAGS; do run1 $TAG $NM $REPS; done
      done
    done
    ;;
  *) echo "usage: $0 gen|build|run|all ..." ;;
esac
