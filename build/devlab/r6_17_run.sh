#!/bin/bash
# r6_17 - same driver as r6_13 but with caller-supplied args.
# usage: bash r6_17_run.sh <reps> <K> <n> <m> <hits>
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=/workspace/dsh/c6/install/vendors/custom
H=/workspace/dsh/c6/harness
source $I/bin/set_env.bash 2>/dev/null
g++ -O2 -std=c++17 -ffp-contract=off $H/driver.cpp -o $H/driver \
    -I$AH/include -I$I/op_api/include \
    -L$I/op_api/lib -L$AH/lib64 \
    -lcust_opapi -lnnopbase -lascendcl \
    -Wl,-rpath,$I/op_api/lib -Wl,-rpath,$AH/lib64 2>&1 | head -20
echo "g++ rc=$?"
LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH \
ASCEND_CUSTOM_OPP_PATH=$I \
    $H/driver "$@"
echo "----- driver rc=$? -----"
