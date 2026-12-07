#!/bin/bash
# devlab1: 构建 v2335-us4-fma 的测量副本（BD 覆盖 + P0 探针），并编 driver。
set +e
R=/workspace/run_9502
TAG=dev1p0
V=$R/inst/$TAG
L=/workspace/devlab1/logs
mkdir -p $L
bash $R/build.sh /workspace/devlab1/src $TAG > $L/build_$TAG.log 2>&1
echo "build_rc=$?" >> $L/build_$TAG.log
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=$V/install/vendors/customize
g++ -O2 -std=c++17 -I$I/op_api/include -I$AH/include \
  -o /workspace/devlab1/bin/devlab1_driver /workspace/devlab1/driver.cpp \
  -L$I/op_api/lib -L$AH/lib64 -lcust_opapi -lnnopbase -lascendcl -ldl > $L/gpp.log 2>&1
echo "gpp_rc=$?" >> $L/gpp.log
ls -l /workspace/devlab1/bin/devlab1_driver >> $L/gpp.log 2>&1
md5sum $I/op_api/lib/libcust_opapi.so >> $L/build_$TAG.log
echo "ALL_DONE $(date +%H:%M:%S)" >> $L/build_$TAG.log
