#!/bin/bash
# sw4.sh <tag> -- c5-class (fp16 D=3) + K>64 probes on 910B3
set +e
TAG=${1:-v2136}
R=/workspace/run_9502
REP=$R/reports/sw
PY=/usr/local/python3.12.16/bin/python3
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
V=$R/inst/$TAG
I=$V/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
mkdir -p $REP/bins
LOG=$REP/sw4.$TAG.log
: > $LOG
one() {
  C=$1; DT=$2; D=$3; KK=$4; NN=$5; MM=$6
  B=$REP/bins/$C
  rm -rf $B
  mkdir -p $B
  $PY $R/oracle_s.py $MM $KK $NN $D 0.15 $B $DT 1 1 0 batch 30 0.1 >> $LOG 2>&1
  echo "##### $C dt=$DT D=$D K=$KK n=$NN m=$MM" >> $LOG
  $R/bin/driver3 $MM $KK $NN $D 0.15 3 $B $DT 0 >> $LOG 2>&1
}
one c5a fp16 3 32 8192  1024
one c5b fp16 3 64 8192  1024
one c5c fp16 3 32 16384 512
one c5d fp16 3 64 4096  1024
one k128 fp32 2 128 4096 512
one k48s fp32 2 48  4096 512
grep -E "^#####|^ORACLE|^RUN|^TIMING" $LOG
