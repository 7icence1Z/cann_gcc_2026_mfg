#!/bin/bash
# sw.sh <tag> -- c4-class envelope sweep at judge-like density (scaled lattice G=30 s=0.1 r=1.0)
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
LOG=$REP/sw.$TAG.log
: > $LOG
one() {
  C=$1; DT=$2; D=$3; KK=$4; NN=$5; MM=$6
  B=$REP/bins/$C
  rm -rf $B
  mkdir -p $B
  echo "##### $C K=$KK n=$NN m=$MM" >> $LOG
  $PY $R/oracle_s.py $MM $KK $NN $D 1.0 $B $DT 1 1 0 batch 30 0.1 >> $LOG 2>&1
  $R/bin/driver3 $MM $KK $NN $D 1.0 3 $B $DT 0 >> $LOG 2>&1
}
one sA fp32 2 64 4096 1024
one sB fp32 2 64 4096 512
one sC fp32 2 64 4096 256
one sD fp32 2 64 2048 1024
one sE fp32 2 32 4096 1024
grep -E "^#####|^ORACLE|^RUN|^TIMING" $LOG
