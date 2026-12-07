#!/bin/bash
set +e
R=/workspace/run_9502
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=$R/inst/dbgA/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
J=$R/reports/judge_fix
$R/bin/driver3 16384 64 16384 2 0.26 5 $J/c4_j fp32 0 > /tmp/dbgA.c4j.log 2>&1
$R/bin/driver3 5120 64 61440 3 0.52 5 $J/c5_j fp16 0 > /tmp/dbgA.c5j.log 2>&1
$R/bin/driver3 24576 31 6144 2 0.25 5 $J/c6_j fp32 0 > /tmp/dbgA.c6j.log 2>&1
$R/bin/driver3 16384 64 24576 2 0.6 5 $R/reports/prep/sweep3/e_m448n16k fp32 0 > /tmp/dbgA.c4k.log 2>&1
for f in /tmp/dbgA.c4j.log /tmp/dbgA.c5j.log /tmp/dbgA.c6j.log /tmp/dbgA.c4k.log; do
  echo "@@ $f"
  grep -a -E "^RUN|^TIMING|^MSG" $f
done
