#!/bin/bash
# H1 (C clamp 512) and H4 (512-lane Gather split): build + run s2 and c6_j.
R=/workspace/run_9502
I=$R/inst
source /usr/local/Ascend/ascend-toolkit/set_env.sh
export ASCEND_CUSTOM_OPP_PATH=$I

for T in H1 H4; do
  rm -rf $R/src_dbg$T
  cp -r $R/src_v2325_b4 $R/src_dbg$T
  python3 /tmp/patch_h.py $T $R/src_dbg$T/op_kernel/radius.cpp || { echo "$T PATCH FAIL"; continue; }
  bash $R/build.sh $R/src_dbg$T dbg$T > /tmp/b$T.log 2>&1
  echo "$T build rc=$?"
done

runone() {  # tag fixture m K n D r bindir
  local T=$1 F=$2
  shift 2
  export ASCEND_CUSTOM_OPP_PATH=$I/dbg$T
  source $I/dbg$T/bin/set_env.bash
  export LD_LIBRARY_PATH=$I/dbg$T/op_api/lib:/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64:$LD_LIBRARY_PATH
  $R/bin/driver3 "$@" > /tmp/$T.$F.log 2>&1
  echo "$T $F :: $(grep -a -m1 '^RUN' /tmp/$T.$F.log)"
  echo "$T $F PC :: $(grep -a -o 'current: 0x[0-9a-f]*' /tmp/$T.$F.log | head -1)"
}

for T in H1 H4; do
  runone $T s2  512 64 16384 2 0.26 5 $R/reports/dbgB/s2 fp32
  runone $T c6j 24576 31 6144 2 0.25 5 $R/reports/judge_fix/c6_j fp32
done
echo ALLDONE
