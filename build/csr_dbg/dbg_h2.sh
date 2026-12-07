#!/bin/bash
R=/workspace/run_9502
I=$R/inst
source /usr/local/Ascend/ascend-toolkit/set_env.sh
export ASCEND_CUSTOM_OPP_PATH=$I

for T in H1 H4; do
  rm -rf $R/src_dbg$T
  cp -r $R/src_v2325_b4 $R/src_dbg$T
  python3 /tmp/patch_h.py $T $R/src_dbg$T/op_kernel/radius.cpp
  bash $R/build.sh $R/src_dbg$T dbg$T > /tmp/b$T.log 2>&1
  echo "$T build rc=$?"
done

for T in H1 H4; do
  export ASCEND_CUSTOM_OPP_PATH=$I/dbg$T
  source $I/dbg$T/bin/set_env.bash
  export LD_LIBRARY_PATH=$I/dbg$T/op_api/lib:/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64:$LD_LIBRARY_PATH
  $R/bin/driver3 512 64 16384 2 0.26 5 $R/reports/dbgB/s2 fp32 > /tmp/$T.s2.log 2>&1
  echo "$T s2 :" $(grep -a -m1 '^RUN' /tmp/$T.s2.log)
  echo "$T s2 pc:" $(grep -a -o 'current: 0x[0-9a-f]*' /tmp/$T.s2.log | head -1)
  $R/bin/driver3 24576 31 6144 2 0.25 5 $R/reports/judge_fix/c6_j fp32 > /tmp/$T.c6j.log 2>&1
  echo "$T c6j :" $(grep -a -m1 '^RUN' /tmp/$T.c6j.log)
  echo "$T c6j pc:" $(grep -a -o 'current: 0x[0-9a-f]*' /tmp/$T.c6j.log | head -1)
done
echo ALLDONE
