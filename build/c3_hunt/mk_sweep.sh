#!/bin/bash
# mk_sweep.sh —— 编译 sweep.cpp（对 pinstall/v550 那套头/库；只依赖 aclnn 头与 cust_opapi）
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
R=/workspace/dsh/wr/ab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=$R/pinstall/v550/vendors/custom
echo "=== compile sweep  AH=$AH  I=$I ==="
test -d $I/op_api/include && echo "INC ok" || echo "INC MISSING"
g++ -O2 -std=c++17 -ffp-contract=off $R/c3bin/sweep.cpp -o $R/c3bin/sweep \
    -I$AH/include -I$I/op_api/include \
    -L$I/op_api/lib -L$AH/lib64 \
    -lcust_opapi -lnnopbase -lascendcl \
    -Wl,-rpath,$I/op_api/lib -Wl,-rpath,$AH/lib64 2>&1 | head -40
echo "g++ rc=$?  bin=$(stat -c %s $R/c3bin/sweep 2>/dev/null || echo NONE) B"
