#!/bin/bash
# us4 dead-variant runner (V=/workspace/us4/v_dead)
set +e
if [ "$1" = "kick" ]; then
  setsid nohup bash /workspace/us4/us4_run2.sh > /workspace/us4/logs/matrix2.log 2>&1 < /dev/null &
  echo KICKED
  exit 0
fi
V=/workspace/us4/v_dead
M=75; KK=32; NN=2048; DD=3; RR=2.0; DT=fp16
run1() {
  local tag=$1 bd=$2 var=$3 lc=$4 wu=$5
  US4_BD=$bd US4_VAR=$var US4_LC=$lc US4_WU=$wu \
    bash /workspace/us4/us4_case.sh inner $V $M $KK $NN $DD $RR $DT $tag > /workspace/us4/logs/$tag.log 2>&1
  echo "DONE $tag"
}
run1 dead_t0_b20 20 1 5 3
run1 dead_t0_b1  1  1 5 3
run1 dead_t0_b20_cold 20 1 1 0
run1 dead_D_b20 20 4 5 3
echo ALLDONE2
