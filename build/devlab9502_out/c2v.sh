#!/bin/bash
# c2v.sh <tag|gen> <mode> -- c2 (bx=4,by=4) at r=0.1 with a selectable x-window convention
set +e
R=/workspace/run_9502
PY=/usr/local/python3.12.16/bin/python3
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
MODE=${2:-all}
B=$R/reports/lattJ/bins/c2r01_$MODE
if [ "$1" = "gen" ]; then
  rm -rf $B; mkdir -p $B
  $PY $R/oracle_int.py 160 32 1024 2 0.1 $B fp32 4 4 0 $MODE
  echo "=== gen $MODE done ==="
  exit 0
fi
TAG=$1
V=$R/inst/$TAG; I=$V/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
echo "--- $TAG mode=$MODE ---"
$R/bin/driver3 160 32 1024 2 0.1 10 $B fp32 0 2>&1 | grep -E "^RUN|MM i=0 |MM i=1 "
