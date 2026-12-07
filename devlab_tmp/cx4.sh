#!/bin/bash
# cx4.sh -- build driver4 (rich diagnostics) against the installed p1v2643g op api
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=/workspace/run_9502/inst/${1:-p1v2643g}/install/vendors/customize
g++ -O2 -std=c++17 -I$I/op_api/include -I$AH/include \
    -o /workspace/run_9502/bin/driver4 /workspace/run_9502/src/driver4.cpp \
    -L$I/op_api/lib -L$AH/lib64 -lcust_opapi -lnnopbase -lascendcl -ldl 2>&1 | head -30
echo "gpp rc=${PIPESTATUS[0]}"
ls -l /workspace/run_9502/bin/driver4
