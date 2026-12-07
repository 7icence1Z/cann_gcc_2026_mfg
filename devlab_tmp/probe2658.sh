#!/bin/bash
set +e
R=/workspace/run_9502
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
source /usr/local/Ascend/ascend-toolkit/set_env.sh > /dev/null 2>&1
I=$R/inst/p1v2648wb/install/vendors/customize
source $I/bin/set_env.bash > /dev/null 2>&1
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
echo "== probe start $(date +%H:%M:%S)"
timeout 120 $R/bin/driver4 4096 32 8192 2 0.126 3 $R/reports/bench9/c6 probe 0 0
echo "== probe rc=$? $(date +%H:%M:%S)"
