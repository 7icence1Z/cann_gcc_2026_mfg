#!/bin/bash
set -u
R=/tmp/bench_c4c5_40aiv
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
source /usr/local/Ascend/ascend-toolkit/set_env.sh
I=$R/inst/v2597-c3vec/install/vendors/customize
g++ -O2 -std=c++17 -I$I/op_api/include -I$AH/include -o $R/driver $R/driver.cpp -L$I/op_api/lib -L$AH/lib64 -lcust_opapi -lnnopbase -lascendcl -ldl
mkdir -p $R/results
if pgrep -af '[d]river3|[u]ab\.sh'; then echo 'BUSY_OTHER_NPU_JOBS'; exit 75; fi
runone() {
 TAG=$1; C=$2; M=$3; N=$4; D=$5; RR=$6; DT=$7; ROUND=$8
 I=$R/inst/$TAG/install/vendors/customize
 echo "BEGIN $TAG $C r=$RR round=$ROUND $(date -Iseconds)"
 export ASCEND_CUSTOM_OPP_PATH=$I
 export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:${LD_LIBRARY_PATH:-}
 md5sum $I/op_api/lib/libcust_opapi.so
 timeout -k 5 90 $R/driver $M 64 $N $D $RR 3 $R/fix/${C}_${RR} $DT 0 $R/results/${TAG}_${C}_${RR}_${ROUND}.bin
 echo "PROCESS_RC=$?"
 echo "END $TAG $C r=$RR round=$ROUND"
}
for ROUND in 1 2; do
 for RR in 0.1 0.126 2.0; do
  TAGS='v2597-c3vec v2599-c4cellub v2571-yub v2599-c4cellub'
  if [ "$ROUND" = 2 ]; then TAGS='v2599-c4cellub v2571-yub v2599-c4cellub v2597-c3vec'; fi
  for TAG in $TAGS; do
   runone $TAG c4 20480 20480 2 $RR fp32 $ROUND
  done
 done
 for RR in 0.5 0.635 2.0; do
  TAGS='v2597-c3vec v2606-c5fast'
  if [ "$ROUND" = 2 ]; then TAGS='v2606-c5fast v2597-c3vec'; fi
  for TAG in $TAGS; do
   runone $TAG c5 5120 60000 3 $RR fp16 $ROUND
  done
 done
done
