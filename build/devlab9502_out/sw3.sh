#!/bin/bash
# sw3.sh <tag> -- map the 507035 boundary for c4-class (fp32 D=2 K=64 n=4096)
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
LOG=$REP/sw3.$TAG.log
: > $LOG
one() {
  C=$1; KK=$2; NN=$3; MM=$4
  B=$REP/bins/$C
  rm -rf $B
  mkdir -p $B
  $PY $R/oracle_s.py $MM $KK $NN 2 0.15 $B fp32 1 1 0 batch 30 0.1 >> $LOG 2>&1
  echo "##### $C K=$KK n=$NN m=$MM" >> $LOG
  $R/bin/driver3 $MM $KK $NN 2 0.15 3 $B fp32 0 >> $LOG 2>&1
}
one m640 64 4096 640
one m768 64 4096 768
one m896 64 4096 896
one k48 48 4096 1024
one k56 56 4096 1024
grep -E "^#####|^ORACLE|^RUN|^TIMING" $LOG
