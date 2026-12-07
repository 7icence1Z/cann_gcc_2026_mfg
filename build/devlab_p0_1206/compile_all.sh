#!/bin/bash
# Compile the two measurement drivers against each installed custom-opp package.
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
B=/workspace/devlab_p0_1206
mkdir -p $B/bin $B/logs
for TAG in p0v2625 p0v2627; do
  I=/workspace/run_9502/inst/$TAG/install/vendors/customize
  g++ -O2 -std=c++17 -I$I/op_api/include -I$AH/include \
      -o $B/bin/driver_p0_$TAG $B/driver_p0.cpp \
      -L$I/op_api/lib -L$AH/lib64 -lcust_opapi -lnnopbase -lascendcl -ldl \
      > $B/logs/gpp_p0_$TAG.log 2>&1
  echo "gpp_${TAG}_rc=$?"
  ls -l $B/bin/driver_p0_$TAG
done
