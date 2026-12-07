#!/bin/bash
# latt8.sh <tag> -- K=32 crash boundary vs m (n=4096 fp32 D=2 r=0.1 lattice)
set +e
TAG=${1:-v2136}
R=/workspace/run_9502
V=$R/inst/$TAG
I=$V/install/vendors/customize
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
PY=/usr/local/python3.12.16/bin/python3
REP=$R/reports/${TAG}_latt8
mkdir -p $REP/bins
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
LOG=$REP/latt8.log
: > $LOG

one() {
  C=$1; DT=$2; D=$3; KK=$4; NN=$5; MM=$6; RR=$7; IGN=$8
  B=$REP/bins/$C
  rm -rf $B; mkdir -p $B
  echo "===== $C n=$NN m=$MM K=$KK rows/core=$((MM/40)) out=$((16*MM*KK))B =====" >> $LOG
  $PY $R/oracle_int.py $MM $KK $NN $D $RR $B $DT 1 1 $IGN batch 10 >> $LOG 2>&1
  $R/bin/driver3 $MM $KK $NN $D $RR 5 $B $DT $IGN 2>&1 | grep -E "RUN|TIMING|MSG" >> $LOG
}

one m512  fp32 2 32 4096 512  0.1 0
one m768  fp32 2 32 4096 768  0.1 0
one m1024 fp32 2 32 4096 1024 0.1 0
one m1536 fp32 2 32 4096 1536 0.1 0
one m2048 fp32 2 32 4096 2048 0.1 0
echo "=== latt8 done ===" >> $LOG
