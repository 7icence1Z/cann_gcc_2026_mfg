#!/bin/bash
# bi-test: which install first broke c6 / c2 (no rebuild, uses existing installs)
set +e
R=/workspace/run_9502
REP=$R/reports/prep
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
OUT=$R/reports/dbgBisect
mkdir -p $OUT
LOG=$OUT/bisect.log
: > $LOG
runone() { # tag cell MM KK NN D RR B DT dir
  TAG=$1; C=$2; MM=$3; KK=$4; NN=$5; D=$6; RR=$7; B=$8; DT=$9; DIR=${10}
  V=$R/inst/$TAG
  I=$V/install/vendors/customize
  [ -d "$I" ] || { echo "$TAG $C NO_INSTALL" >> $LOG; return; }
  ( source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
    source $I/bin/set_env.bash 2>/dev/null
    export ASCEND_CUSTOM_OPP_PATH=$I
    export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
    $R/bin/driver3 $MM $KK $NN $D $RR 5 $B $DT 0 $DIR > $OUT/$TAG.$C.log 2>&1 )
  echo "$TAG $C :: $(grep -a -E '^RUN' $OUT/$TAG.$C.log) :: $(grep -a -E '^TIMING' $OUT/$TAG.$C.log | sed -e 's/TIMING n=[0-9]* //')" >> $LOG
}
for T in v2125 v2136 v2151 v2152 v2153 v2154 v2325; do
  runone $T c6 1024 24 4096 2 0.12 5 fp32 $REP/bins/c6p
done
for T in v2125 v2136 v2151 v2152 v2153 v2154 v2325; do
  runone $T c2 160 32 1024 2 0.12 5 fp32 $R/reports/lattJ/bins/c2a12
done
cat $LOG
