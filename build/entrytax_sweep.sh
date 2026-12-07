#!/bin/bash
# /workspace/entrytax/sweep.sh <tag> <mode>
#   mode=t0     rung0 空核，BD = 1..48 全扫（每档 20 reps，driver3 打 min/median）
#   mode=lad    rung1/2/3（+tiling DMA / +InitBuffer / +SyncAll），BD = 1 / 20 / 40
#   mode=real   rung4 真机身（c1 形状：m=75 k=32 n=1024 D=3 fp32 r=0.1）
set +e
TAG=$1; MODE=$2
R=/workspace/run_9502
V=$R/inst/$TAG
I=$V/install/vendors/customize
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
PY=/usr/local/python3.12.16/bin/python3
ET=/workspace/entrytax
LOG=$ET/out_$MODE.log
: > $LOG
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
echo "tag=$TAG mode=$MODE start=$(date +%H:%M:%S)" >> $LOG
md5sum $ET/src_et/op_kernel/radius.cpp $I/op_api/lib/libcust_opapi.so >> $LOG 2>&1

B=$ET/bins/c1
if [ -z "$(ls -A $B 2>/dev/null)" ]; then
  rm -rf $B; mkdir -p $B
  $PY $R/oracle_gen.py 75 32 1024 3 0.1 $B fp32 1 1 0 batch > $ET/oracle.log 2>&1
fi
echo "bins=$(ls $B 2>/dev/null | tr '\n' ' ')" >> $LOG

one() {   # one <BD> <RUNG> <reps>
  BD=$1; RUNG=$2; REPS=$3
  export BD RUNG
  O=$($R/bin/driver3 75 32 1024 3 0.1 $REPS $B fp32 0 2>&1 | grep -E "^TIMING")
  echo "bd=$BD rung=$RUNG $O" >> $LOG
}

case "$MODE" in
  t0)   for b in 1 2 4 8 12 16 20 24 28 32 36 40 48; do one $b 0 20; done ;;
  lad)  for b in 1 20 40; do one $b 1 20; one $b 2 20; one $b 3 20; done ;;
  real) for b in 1 14 19 20 40; do one $b 4 20; done ;;
esac
echo "done $MODE $(date +%H:%M:%S)" >> $LOG
