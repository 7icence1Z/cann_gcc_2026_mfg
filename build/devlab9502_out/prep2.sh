#!/bin/bash
# prep2.sh gen4|gen5|gen3|runN  -- judge-scale c3/c4/c5 real-shape fixtures on 910B3
set +e
R=/workspace/run_9502
REP=$R/reports/prep
PY=/usr/local/python3.12.16/bin/python3
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
mkdir -p $REP/big
case $1 in
gen4)
  mkdir -p $REP/big/c4real
  $PY $R/oracle_s.py 16384 64 20480 2 0.6 $REP/big/c4real fp32 1 1 0 all 1000 0.05
  ;;
gen3)
  mkdir -p $REP/big/c3real
  $PY $R/oracle_s.py 2048 64 20480 2 0.6 $REP/big/c3real fp16 1 1 0 all 1000 0.05
  ;;
gen5)
  mkdir -p $REP/big/c5real
  $PY $R/oracle_s.py 4096 64 61440 3 1.6 $REP/big/c5real fp16 1 1 0 all 1000 0.05
  ;;
run4)
  V=$R/inst/v2136
  I=$V/install/vendors/customize
  source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
  source $I/bin/set_env.bash 2>/dev/null
  export ASCEND_CUSTOM_OPP_PATH=$I
  export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  $R/bin/driver3 16384 64 20480 2 0.6 3 $REP/big/c4real fp32 0 > $REP/c4real.log 2>&1
  grep -E "^RUN|^TIMING|ws_bytes|nb_x" $REP/c4real.log
  ;;
run3)
  V=$R/inst/v2136
  I=$V/install/vendors/customize
  source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
  source $I/bin/set_env.bash 2>/dev/null
  export ASCEND_CUSTOM_OPP_PATH=$I
  export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  $R/bin/driver3 2048 64 20480 2 0.6 3 $REP/big/c3real fp16 0 > $REP/c3real.log 2>&1
  grep -E "^RUN|^TIMING|ws_bytes|nb_x" $REP/c3real.log
  ;;
run5)
  V=$R/inst/v2136
  I=$V/install/vendors/customize
  source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
  source $I/bin/set_env.bash 2>/dev/null
  export ASCEND_CUSTOM_OPP_PATH=$I
  export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  $R/bin/driver3 4096 64 61440 3 1.6 3 $REP/big/c5real fp16 0 > $REP/c5real.log 2>&1
  grep -E "^RUN|^TIMING|ws_bytes|nb_x" $REP/c5real.log
  ;;
esac
