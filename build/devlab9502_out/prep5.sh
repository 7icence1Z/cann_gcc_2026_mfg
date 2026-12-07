#!/bin/bash
# prep5.sh -- find the smallest m that lets K=64 reach judge-scale n (c4/c3 proxies)
set +e
R=/workspace/run_9502
REP=$R/reports/prep/sweep3
PY=/usr/local/python3.12.16/bin/python3
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
V=$R/inst/v2136
I=$V/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
mkdir -p $REP
LOG=$REP/sweep3.log
: > $LOG
probe() {
  C=$1; DT=$2; D=$3; KK=$4; NN=$5; MM=$6; RR=$7
  B=$REP/$C
  rm -rf $B
  mkdir -p $B
  $PY $R/oracle_s.py $MM $KK $NN $D $RR $B $DT 1 1 0 all 1000 0.05 >> $LOG 2>&1
  $R/bin/driver3 $MM $KK $NN $D $RR 3 $B $DT 0 >> $LOG 2>&1
  echo "##### $C dt=$DT K=$KK n=$NN m=$MM" >> $LOG
}
probe e_m448n16k fp32 2 64 16384 448 0.6
probe f_m448n24k fp32 2 64 24576 448 0.9
probe g_m256n16k fp32 2 64 16384 256 0.6
probe h_m896n8k  fp32 2 64 8192  896 0.45
probe i_m448n8k  fp32 2 64 8192  448 0.45
grep -E "^#####|^ORACLE|^RUN|^TIMING" $LOG
