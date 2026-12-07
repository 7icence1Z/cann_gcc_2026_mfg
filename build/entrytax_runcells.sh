#!/bin/bash
# run_cells.sh <tag> [reps]
set +e
TAG=${1:-v2136}
REPS=${2:-40}
R=/workspace/run_9502
V=$R/inst/$TAG
I=$V/install/vendors/customize
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
PY=/usr/local/python3.12.16/bin/python3
REP=$R/reports/$TAG
mkdir -p $REP/bins
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
LOG=$REP/cells.log
PROG=$REP/progress
rm -f $LOG
echo "=== $TAG cells start $(date +%H:%M:%S) reps=$REPS ===" > $PROG
md5sum $I/op_api/lib/libcust_opapi.so >> $PROG

run_one() {
  C=$1; DT=$2; D=$3; KK=$4; NN=$5; MM=$6; RR=$7; IGN=$8; BX=$9; BY=${10}
  B=$REP/bins/$C
  rm -rf $B; mkdir -p $B
  echo "===== $C dt=$DT D=$D K=$KK n=$NN m=$MM r=$RR ign=$IGN bx=$BX by=$BY =====" >> $LOG
  $PY $R/oracle_gen.py $MM $KK $NN $D $RR $B $DT $BX $BY $IGN batch >> $LOG 2>&1
  $R/bin/driver3 $MM $KK $NN $D $RR $REPS $B $DT $IGN >> $LOG 2>&1
  echo "[$C] finished $(date +%H:%M:%S)" >> $PROG
}

run_one c1 fp32 3   32 1024  75     0.1  0 1 1
run_one c7 fp16 3   32 1024  75     0.1  0 1 1
run_one c6 fp32 2   2  4096  21846  0.1  0 1 1
run_one c3 fp16 2   64 4096  4096   0.1  0 1 1
run_one c4 fp32 2   32 20480 22272  0.1  1 1 1
run_one c5 fp16 3   64 61440 5120   0.1  0 1 1
run_one c2 fp32 2   32 1024  160    0.1  0 4 4
run_one c8 fp16 2   32 1024  160    0.1  0 1 4

echo "=== $TAG cells end $(date +%H:%M:%S) ===" >> $PROG
touch $REP/done
