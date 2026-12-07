#!/bin/bash
# usage: run_suite.sh <tag> <driver> <out.json>
set +e
TAG=$1
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=/workspace/run_9502/inst/$TAG/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
/usr/local/python3.12.16/bin/python3 /workspace/devlab_p0_1206/run_suite.py "$TAG" "$2" "$3"
