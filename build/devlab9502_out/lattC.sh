#!/bin/bash
# lattC.sh <tag> -- lock the k-class rule: is "k % 8 == 0" the discriminator? (n=4096, D=2, fp32)
set +e
TAG=${1:-v2136}
R=/workspace/run_9502
V=$R/inst/$TAG
I=$V/install/vendors/customize
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
PY=/usr/local/python3.12.16/bin/python3
REP=$R/reports/${TAG}_lattC
mkdir -p $REP/bins
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
LOG=$REP/lattC.log
: > $LOG

one() {
  C=$1; DT=$2; D=$3; KK=$4; NN=$5; MM=$6; RR=$7; IGN=$8
  B=$REP/bins/$C
  rm -rf $B; mkdir -p $B
  echo "===== $C K=$KK (k%8=$((KK%8)) k&7=$((KK&7))) n=$NN m=$MM r=$RR =====" >> $LOG
  $PY $R/oracle_int.py $MM $KK $NN $D $RR $B $DT 1 1 $IGN batch 10 >> $LOG 2>&1
  $R/bin/driver3 $MM $KK $NN $D $RR 5 $B $DT $IGN 2>&1 | grep -E "RUN|TIMING|MSG" >> $LOG
}

one k24m1k fp32 2 24 4096 1024 0.1 0
one k12m512 fp32 2 12 4096 512 0.1 0
one k8m1k  fp32 2 8  4096 1024 0.1 0
one k40m512 fp32 2 40 4096 512 0.1 0
echo "=== lattC done ===" >> $LOG
