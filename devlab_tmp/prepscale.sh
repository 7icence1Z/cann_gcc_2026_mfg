#!/bin/bash
set +e
R=/workspace/run_9502
for N in 4096 16384 32768; do
  U=c6x$N
  mkdir -p $R/reports/bench9/$U
  python3 $R/oracle_gen.py 4096 32 $N 2 0.126 $R/reports/bench9/$U fp32 1 1 0 batch
  I=$R/inst/p1v2647prep/install/vendors/customize
  source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
  source $I/bin/set_env.bash 2>/dev/null
  export ASCEND_CUSTOM_OPP_PATH=$I
  export LD_LIBRARY_PATH=$I/op_api/lib:/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64:$LD_LIBRARY_PATH
  echo "### prep n=$N"
  $R/bin/driver4 4096 32 $N 2 0.126 15 $R/reports/bench9/$U fp32 0 1 2>&1 | grep -E "^(ORACLE|TIMING)"
done
