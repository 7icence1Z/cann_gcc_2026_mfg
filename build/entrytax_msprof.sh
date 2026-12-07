#!/bin/bash
# msprof.sh <tag> <cell> <dt> <D> <K> <n> <m> <r> <ign> [reps]
set +e
TAG=$1; C=$2; DT=$3; D=$4; KK=$5; NN=$6; MM=$7; RR=$8; IGN=$9; REPS=${10:-3}
R=/workspace/run_9502
V=$R/inst/$TAG
I=$V/install/vendors/customize
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
MP=/usr/local/Ascend/cann-9.2.1/bin/msprof
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
O=$R/reports/msprof/$TAG/$C
rm -rf $O; mkdir -p $O
B=${BIN:-$R/reports/$TAG/bins/$C}
if [ ! -d $B ]; then echo "NOFIX $B"; exit 1; fi
$MP --output=$O --aic-metrics=PipeUtilization --ai-core=on \
    --application="$R/bin/driver3 $MM $KK $NN $D $RR $REPS $B $DT $IGN" > $O/msprof.log 2>&1
echo "MSPROF_RC=$?"
find $O -name '*.csv' | sort
find $O -name '*.json' -maxdepth 4 | sort | head -5
