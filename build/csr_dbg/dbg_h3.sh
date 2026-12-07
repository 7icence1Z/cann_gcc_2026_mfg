#!/bin/bash
R=/workspace/run_9502
source /usr/local/Ascend/ascend-toolkit/set_env.sh
for T in H1 H4; do
  V=$R/inst/dbg$T
  I=$V/install/vendors/customize
  source $I/bin/set_env.bash
  export ASCEND_CUSTOM_OPP_PATH=$I
  export LD_LIBRARY_PATH=$I/op_api/lib:/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64:$LD_LIBRARY_PATH
  $R/bin/driver3 512 64 16384 2 0.26 5 $R/reports/dbgB/s2 fp32 > /tmp/$T.s2.log 2>&1
  echo "$T s2 :" $(grep -a -m1 '^RUN' /tmp/$T.s2.log)
  echo "$T s2 pc:" $(grep -a -o 'current: 0x[0-9a-f]*' /tmp/$T.s2.log | head -1)
  $R/bin/driver3 24576 31 6144 2 0.25 5 $R/reports/judge_fix/c6_j fp32 > /tmp/$T.c6j.log 2>&1
  echo "$T c6j :" $(grep -a -m1 '^RUN' /tmp/$T.c6j.log)
  echo "$T c6j pc:" $(grep -a -o 'current: 0x[0-9a-f]*' /tmp/$T.c6j.log | head -1)
done
echo ALLDONE
