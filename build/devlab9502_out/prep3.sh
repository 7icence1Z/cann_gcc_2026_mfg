#!/bin/bash
# prep3.sh -- boundary sweep: which (m, K, n) actually RUN on 910B3 with v2136
set +e
R=/workspace/run_9502
REP=$R/reports/prep/sweep
PY=/usr/local/python3.12.16/bin/python3
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
V=$R/inst/v2136
I=$V/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
mkdir -p $REP
LOG=$REP/sweep.log
: > $LOG
probe() {
  C=$1; DT=$2; D=$3; KK=$4; NN=$5; MM=$6; RR=$7; S=$8
  B=$REP/$C
  rm -rf $B
  mkdir -p $B
  G=1000
  $PY $R/oracle_s.py $MM $KK $NN $D $RR $B $DT 1 1 0 all $G $S >> $LOG 2>&1
  $R/bin/driver3 $MM $KK $NN $D $RR 2 $B $DT 0 >> $LOG 2>&1
  echo "##### $C dt=$DT D=$D K=$KK n=$NN m=$MM" >> $LOG
}
probe m1024n20k fp16 2 64 20480 1024 0.6  0.05
probe m1280n20k fp16 2 64 20480 1280 0.6  0.05
probe m1536n20k fp16 2 64 20480 1536 0.6  0.05
probe m1792n20k fp16 2 64 20480 1792 0.6  0.05
probe m2048n2k  fp16 2 64 2048  2048 0.6  0.05
probe m4096n2k  fp16 2 64 2048  4096 0.6  0.05
probe m8192n2k  fp16 2 64 2048  8192 0.6  0.05
grep -E "^#####|^ORACLE|^RUN|^TIMING" $LOG
