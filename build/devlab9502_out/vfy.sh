#!/bin/bash
# vfy.sh <tag> <bindir> <m> <K> <n> <D> <r> <dt> [ign]
set +e
R=/workspace/run_9502
TAG=$1
V=$R/inst/$TAG
I=$V/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64:$LD_LIBRARY_PATH
$R/bin/driver3 $3 $4 $5 $6 $7 3 $2 $8 ${9:-0} > /tmp/vfy.out 2>&1
grep -E "^RUN" /tmp/vfy.out
head -6 /tmp/vfy.out
