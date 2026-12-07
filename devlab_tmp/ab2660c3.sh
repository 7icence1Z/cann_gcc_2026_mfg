#!/bin/bash
# ab2660c3.sh -- c3 only, 21 interleaved pairs, reps=7: baseline p1v2648wb vs p1v2660qhoist
# Goal: pin c3's median with ~+-1% because c3 reads bimodal (45us / 56us clusters).
set +e
R=/workspace/run_9502
REP=$R/reports/bench9
LOG=$R/logs/ab2660c3.log
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
: > $LOG
source /usr/local/Ascend/ascend-toolkit/set_env.sh > /dev/null 2>&1

run_one () {
  TAG=$1
  I=$R/inst/$TAG/install/vendors/customize
  source $I/bin/set_env.bash > /dev/null 2>&1
  export ASCEND_CUSTOM_OPP_PATH=$I
  export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  echo "### $TAG c3 m=346 K=64 n=16385 D=2 r=0.126 fp16 reps=7" >> $LOG
  timeout 150 $R/bin/driver4 346 64 16385 2 0.126 7 $REP/c3 fp16 0 0 >> $LOG 2>&1
  echo "### rc=$?" >> $LOG
}

for I2 in $(seq 1 21); do
  echo "--- c3 pair $I2 ---" >> $LOG
  if [ $((I2 % 2)) -eq 1 ]; then
    run_one p1v2648wb
    run_one p1v2660qhoist
  else
    run_one p1v2660qhoist
    run_one p1v2648wb
  fi
done
echo "=== DONE" >> $LOG
