#!/bin/bash
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=/workspace/run_9502/inst/v2136/install/vendors/customize
mkdir -p /workspace/run_9502/bin
g++ -O2 -std=c++17 -I$I/op_api/include -I$AH/include \
    -o /workspace/run_9502/bin/driver3 /workspace/run_9502/src/driver3.cpp \
    -L$I/op_api/lib -L$AH/lib64 -lcust_opapi -lnnopbase -lascendcl -ldl 2>&1 | head -40
echo "gpp rc=${PIPESTATUS[0]}"
ls -l /workspace/run_9502/bin/driver3
echo "--- so md5 ---"
md5sum $I/op_api/lib/libcust_opapi.so
