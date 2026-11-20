#!/bin/bash
# h70 — probe: is the box up, is v373-ntab staged/installed, is the D=3 WR driver there?
set +e
echo "=== h70 probe $(date +%H:%M:%S) ==="
echo "--- variants ---"
ls -1 /workspace/dsh/variants 2>&1
V=/workspace/dsh/variants/v373-ntab
echo "--- $V ---"
ls -1 $V 2>&1
echo "--- MD5.txt ---"
cat $V/MD5.txt 2>&1
echo "--- src md5 ---"
md5sum $V/src/op_kernel/radius.cpp 2>&1
stat -c '%s bytes' $V/src/op_kernel/radius.cpp 2>&1
echo "--- install ---"
ls -1 $V/install/vendors/customize/bin 2>&1
ls -1 $V/install/vendors/customize/op_api/lib 2>&1
echo "--- run dir ---"
ls -1 $V/run 2>&1
echo "--- toolchain ---"
ls -1 /usr/local/python3.12.16/bin/python3 2>&1
which g++ 2>&1
ls -d /usr/local/Ascend/cann-9.2.1/aarch64-linux 2>&1
npu-smi info -t board 2>&1 | head -5
echo "=== h70 done $(date +%H:%M:%S) ==="
