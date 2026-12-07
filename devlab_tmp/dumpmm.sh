#!/bin/bash
# v2644 诊断：直接跑 driver3，把 MM 明细打出来（bench3.sh 把 MM 过滤掉了）
set +e
R=/workspace/run_9502
TAG=${1:-p1v2643g}
I=$R/inst/$TAG/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64:$LD_LIBRARY_PATH
U=${2:-c6d}
M=${3:-4096}
K=${4:-32}
NN=${5:-8192}
D=${6:-2}
RR=${7:-2.0}
DT=${8:-fp32}
echo "=== dump $TAG $U m=$M k=$K n=$NN d=$D r=$RR $DT"
$R/bin/driver3 $M $K $NN $D $RR 3 $R/reports/bench9/$U $DT 0 2>&1 | head -28
