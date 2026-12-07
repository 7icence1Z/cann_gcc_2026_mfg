#!/bin/bash
# c2all.sh <tag|gen> -- c2 fixture with judge "naive full-scan golden" convention (mode=all)
set +e
R=/workspace/run_9502
B=$R/reports/c2all/bins/c2all
PY=/usr/local/python3.12.16/bin/python3
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
if [ "$1" = "gen" ]; then
  rm -rf $B; mkdir -p $B
  $PY $R/oracle_int.py 160 32 1024 2 1.0 $B fp32 4 4 0 all
  echo "=== gen done ==="
  exit 0
fi
TAG=$1
V=$R/inst/$TAG
I=$V/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
echo "--- $TAG c2all ---"
$R/bin/driver3 160 32 1024 2 1.0 10 $B fp32 0 2>&1 | grep -E "RUN|MM i=0 |MM i=1 "
