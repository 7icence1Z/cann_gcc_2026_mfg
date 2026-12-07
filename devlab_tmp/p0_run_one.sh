#!/bin/bash
# usage: run_one.sh <tag> [TO=secs] -- <driver argv...>
set +e
TAG=$1
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=/workspace/run_9502/inst/$TAG/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
shift
timeout -s KILL ${TO:-90} "$@"
echo "EXIT_CODE=$?"
