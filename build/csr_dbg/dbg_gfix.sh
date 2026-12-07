#!/bin/bash
# G1: Gather -> Adds   (keeps the s=1..4 loop structure, removes the gather instruction)
# G2: padding offset c8*4 -> 0 (keeps the gather, removes the A[c8] read)
set +e
R=/workspace/run_9502
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
for T in G1 G2; do
  rm -rf $R/src_dbg$T
  cp -r $R/src_v2325_b4 $R/src_dbg$T
  python3 /tmp/patch_gfix.py $R/src_dbg$T/op_kernel/radius.cpp $T
done
for T in G1 G2; do
  bash $R/build.sh $R/src_dbg$T dbg$T > /tmp/b$T.log 2>&1
  echo "$T build rc=$? $(tail -2 /tmp/b$T.log | head -c 300)"
done
for T in G1 G2; do
  I=$R/inst/dbg$T/install/vendors/customize
  if [ ! -d "$I" ]; then echo "$T :: NO_INSTALL"; continue; fi
  (
    source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
    source $I/bin/set_env.bash 2>/dev/null
    export ASCEND_CUSTOM_OPP_PATH=$I
    export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
    $R/bin/driver3 512 64 16384 2 0.26 3 $R/reports/dbgB/s2 fp32 0 > /tmp/$T.s2.log 2>&1
    $R/bin/driver3 24576 31 6144 2 0.25 3 $R/reports/judge_fix/c6_j fp32 0 > /tmp/$T.c6j.log 2>&1
  )
  echo "$T s2  :: $(grep -a -E '^RUN' /tmp/$T.s2.log)"
  echo "$T c6j :: $(grep -a -E '^RUN' /tmp/$T.c6j.log)"
  echo "$T MSG :: $(grep -a -E 'current:' /tmp/$T.s2.log | head -c 240)"
done
echo ALLDONE
