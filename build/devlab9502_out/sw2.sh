#!/bin/bash
# sw2.sh <tag> -- sparse-density envelope probe for c4-class (K=64 fp32 D=2)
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
LOG=$REP/sw2.$TAG.log
: > $LOG
one() {
  C=$1; KK=$2; NN=$3; MM=$4; RR=$5; G=$6; S=$7
  B=$REP/bins/$C
  rm -rf $B
  mkdir -p $B
  echo "##### $C K=$KK n=$NN m=$MM r=$RR G=$G s=$S" >> $LOG
  $PY $R/oracle_s.py $MM $KK $NN 2 $RR $B fp32 1 1 0 batch $G $S >> $LOG 2>&1
  $R/bin/driver3 $MM $KK $NN 2 $RR 3 $B fp32 0 >> $LOG 2>&1
}
one t1 64 4096  1024 0.15 30 0.1
one t2 64 8192  1024 0.15 30 0.1
one t3 64 16384 1024 0.15 30 0.1
one t4 64 4096  1024 0.05 30 0.1
one t5 64 8192  1024 0.10 30 0.1
grep -E "^#####|^ORACLE|^RUN|^TIMING" $LOG
