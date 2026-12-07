#!/bin/bash
# lattA.sh <tag> -- close out the 507035 boundary: narrow m at n=4096, then the n axis at m=512
set +e
TAG=${1:-v2136}
R=/workspace/run_9502
V=$R/inst/$TAG
I=$V/install/vendors/customize
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
PY=/usr/local/python3.12.16/bin/python3
REP=$R/reports/${TAG}_lattA
mkdir -p $REP/bins
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
LOG=$REP/lattA.log
: > $LOG

one() {
  C=$1; DT=$2; D=$3; KK=$4; NN=$5; MM=$6; RR=$7; IGN=$8
  B=$REP/bins/$C
  rm -rf $B; mkdir -p $B
  echo "===== $C n=$NN m=$MM K=$KK n*m=$((NN*MM)) =====" >> $LOG
  $PY $R/oracle_int.py $MM $KK $NN $D $RR $B $DT 1 1 $IGN batch 10 >> $LOG 2>&1
  $R/bin/driver3 $MM $KK $NN $D $RR 5 $B $DT $IGN 2>&1 | grep -E "RUN|TIMING|MSG" >> $LOG
}

one m1984 fp32 2 32 4096 1984 0.1 0
one m2016 fp32 2 32 4096 2016 0.1 0
one m2040 fp32 2 32 4096 2040 0.1 0
one n6144 fp32 2 32 6144 512 0.1 0
one n8192 fp32 2 32 8192 512 0.1 0
echo "=== lattA done ===" >> $LOG
