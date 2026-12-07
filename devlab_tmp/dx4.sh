#!/bin/bash
# dx4.sh <tag> <unit> <m> <k> <n> <d> <r> <dt> <sent>
set +e
R=/workspace/run_9502
TAG=${1:-p1v2643g}
I=$R/inst/$TAG/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64:$LD_LIBRARY_PATH
U=${2:-c4}
M=${3:-2048}
K=${4:-64}
NN=${5:-20480}
D=${6:-2}
RR=${7:-0.126}
DT=${8:-fp32}
S=${9:-1}
echo "=== d4 $TAG $U m=$M k=$K n=$NN d=$D r=$RR $DT sent=$S"
$R/bin/driver4 $M $K $NN $D $RR 3 $R/reports/bench9/$U $DT 0 $S 2>&1 | grep -E "^(===|VARIANT|shape|ws_bytes|SENTINEL|STAT|RUN|TIMING|GEO|Q |P |D0|MSG)" | head -60
