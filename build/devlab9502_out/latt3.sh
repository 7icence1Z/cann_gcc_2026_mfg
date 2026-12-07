#!/bin/bash
# latt3.sh <tag> -- isolate whether the c6 all(-1) failure is K-driven; find a runnable c4 surrogate
set +e
TAG=${1:-v2136}
R=/workspace/run_9502
V=$R/inst/$TAG
I=$V/install/vendors/customize
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
PY=/usr/local/python3.12.16/bin/python3
REP=$R/reports/${TAG}_latt3
mkdir -p $REP/bins
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
LOG=$REP/latt3.$2.log
: > $LOG

one() {
  C=$1; DT=$2; D=$3; KK=$4; NN=$5; MM=$6; RR=$7; IGN=$8
  B=$REP/bins/$C
  rm -rf $B; mkdir -p $B
  echo "===== $C dt=$DT D=$D K=$KK n=$NN m=$MM r=$RR ign=$IGN =====" >> $LOG
  $PY $R/oracle_int.py $MM $KK $NN $D $RR $B $DT 1 1 $IGN batch >> $LOG 2>&1
  $R/bin/driver3 $MM $KK $NN $D $RR 10 $B $DT $IGN 2>&1 | grep -E "RUN|TIMING|MSG|ORACLE" >> $LOG
}

if [ "$2" = "a" ]; then
one k8   fp32 2 8  4096 512 1.0 0
one k32  fp32 2 32 4096 512 1.0 0
one k2b  fp32 2 2  4096 512 0.1 0
fi
if [ "$2" = "b" ]; then
one c4n8k fp32 2 32 8192 2048 1.0 1
one c4n12k fp32 2 32 12288 2048 1.0 1
fi
echo "=== latt3 $2 done ===" >> $LOG
