#!/bin/bash
set +e
R=/workspace/run_9502
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
F=$R/reports/dbgB
for T in dbgP3 dbgP4 dbgP5; do
  I=$R/inst/$T/install/vendors/customize
  (
    source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
    source $I/bin/set_env.bash 2>/dev/null
    export ASCEND_CUSTOM_OPP_PATH=$I
    export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
    $R/bin/driver3 512 64 16384 2 0.26 3 $F/s2 fp32 0 > /tmp/$T.s2.log 2>&1
  )
  echo "$T :: $(grep -a -E '^RUN' /tmp/$T.s2.log)"
done
