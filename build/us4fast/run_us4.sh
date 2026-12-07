#!/bin/bash
# run_us4.sh <tag> [reps]  —— 只跑 µs 四格（c1/c7/c2/c8），形状取 run_cells.sh 的原班常数。
set +e
TAG=${1:-v2571yub}
REPS=${2:-40}
R=/workspace/run_9502
V=$R/inst/$TAG
I=$V/install/vendors/customize
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
PY=/usr/local/python3.12.16/bin/python3
REP=$R/reports/us4_$TAG
mkdir -p $REP/bins
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
LOG=$REP/cells.log
rm -f $LOG
echo "=== $TAG us4 start $(date +%H:%M:%S) reps=$REPS ===" > $LOG
md5sum $I/op_api/lib/libcust_opapi.so >> $LOG

run_one() {
  C=$1; DT=$2; D=$3; KK=$4; NN=$5; MM=$6; RR=$7; IGN=$8; BX=$9; BY=${10}
  B=$REP/bins/$C
  rm -rf $B; mkdir -p $B
  echo "===== $C dt=$DT D=$D K=$KK n=$NN m=$MM r=$RR ign=$IGN bx=$BX by=$BY =====" >> $LOG
  $PY $R/oracle_gen.py $MM $KK $NN $D $RR $B $DT $BX $BY $IGN batch >> $LOG 2>&1
  $R/bin/driver3 $MM $KK $NN $D $RR $REPS $B $DT $IGN >> $LOG 2>&1
  echo "[$C] done $(date +%H:%M:%S)" >> $LOG
}

run_one c1 fp32 3 32 1024 75   0.1 0 1 1
run_one c7 fp16 3 32 1024 75   0.1 0 1 1
run_one c2 fp32 2 32 1024 160  0.1 0 4 4
run_one c8 fp16 2 32 1024 160  0.1 0 1 4

echo "=== $TAG us4 end $(date +%H:%M:%S) ===" >> $LOG
touch $REP/done
