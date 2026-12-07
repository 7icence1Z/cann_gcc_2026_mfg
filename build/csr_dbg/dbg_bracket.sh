#!/bin/bash
# bracket the 507035 fault site with the predecessor's already-built P3/P4/P5 installs
#   P3 = return before Cast(offT, E, ...)      -> covers s=1..4 loop + s=8.. loop
#   P4 = return after  Cast(offT, E, ...)      -> adds Cast + Add(E,E,pre) + 2 more Casts
#   P5 = return before offT.SetValue(C, ...)   -> full body minus the last scalar tail
set +e
R=/workspace/run_9502
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
F=$R/reports/dbgB
for T in dbgP3 dbgP4 dbgP5; do
  I=$R/inst/$T/install/vendors/customize
  if [ ! -d "$I" ]; then echo "$T :: NO_INSTALL"; continue; fi
  (
    source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
    source $I/bin/set_env.bash 2>/dev/null
    export ASCEND_CUSTOM_OPP_PATH=$I
    export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
    $R/bin/driver3 512 64 16384 2 0.26 3 $F/s2 fp32 0 > /tmp/$T.s2.log 2>&1
    $R/bin/driver3 24576 31 6144 2 0.25 3 $R/reports/judge_fix/c6_j fp32 0 > /tmp/$T.c6j.log 2>&1
  )
  echo "$T s2  :: $(grep -a -E '^RUN' /tmp/$T.s2.log)"
  echo "$T c6j :: $(grep -a -E '^RUN' /tmp/$T.c6j.log)"
  echo "$T MSG :: $(grep -a -E 'error code|vec error' /tmp/$T.s2.log | head -c 300)"
done
echo "== reference: unmodified v2325_b4 on the same two fixtures =="
I=$R/inst/v2325_b4/install/vendors/customize
(
  source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
  source $I/bin/set_env.bash 2>/dev/null
  export ASCEND_CUSTOM_OPP_PATH=$I
  export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  $R/bin/driver3 512 64 16384 2 0.26 3 $F/s2 fp32 0 > /tmp/b4.s2.log 2>&1
)
echo "b4 s2 :: $(grep -a -E '^RUN' /tmp/b4.s2.log)"
