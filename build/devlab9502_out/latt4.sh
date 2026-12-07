#!/bin/bash
# latt4.sh <tag> -- pin the crash boundary: output bytes vs per-core rows (lattice, dense fill=1.0)
set +e
TAG=${1:-v2136}
R=/workspace/run_9502
V=$R/inst/$TAG
I=$V/install/vendors/customize
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
PY=/usr/local/python3.12.16/bin/python3
REP=$R/reports/${TAG}_latt4
mkdir -p $REP/bins
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
LOG=$REP/latt4.$2.log
: > $LOG

one() {
  C=$1; DT=$2; D=$3; KK=$4; NN=$5; MM=$6; RR=$7; IGN=$8
  B=$REP/bins/$C
  rm -rf $B; mkdir -p $B
  echo "===== $C n=$NN m=$MM K=$KK dt=$DT D=$D ign=$IGN out=$((16*MM*KK))B =====" >> $LOG
  $PY $R/oracle_int.py $MM $KK $NN $D $RR $B $DT 1 1 $IGN batch >> $LOG 2>&1
  $R/bin/driver3 $MM $KK $NN $D $RR 5 $B $DT $IGN 2>&1 | grep -E "RUN|TIMING|MSG" >> $LOG
}

if [ "$2" = "a" ]; then
one m512k32  fp32 2 32 8192 512  1.0 1
one m1kk32   fp32 2 32 8192 1024 1.0 1
one m2kk16   fp32 2 16 8192 2048 1.0 1
fi
if [ "$2" = "b" ]; then
one m4kk8    fp32 2 8  8192 4096 1.0 1
one m2kk32   fp32 2 32 4096 2048 1.0 1
fi
echo "=== latt4 $2 done ===" >> $LOG
