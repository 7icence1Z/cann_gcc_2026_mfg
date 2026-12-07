#!/bin/bash
# cmpone.sh <tag:unit:m:K:n:D:r:dt:reps> ...  (no pipes: remote shell is /bin/sh)
set +e
R=/workspace/run_9502
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
for ARG in "$@"; do
  IFS=':' read -r TAG U M K N D RR DT RP <<< "$ARG"
  I=$R/inst/$TAG/install/vendors/customize
  source $I/bin/set_env.bash 2>/dev/null
  export ASCEND_CUSTOM_OPP_PATH=$I
  export LD_LIBRARY_PATH=$I/op_api/lib:/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64:$LD_LIBRARY_PATH
  echo "### $TAG $U m=$M K=$K n=$N D=$D r=$RR $DT n=$RP"
  $R/bin/driver4 $M $K $N $D $RR $RP $R/reports/bench9/$U $DT 0 0 2>&1 | grep -E "^(RUN|TIMING)"
done
