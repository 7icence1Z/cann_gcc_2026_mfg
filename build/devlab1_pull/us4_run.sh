#!/bin/bash
# us4 matrix runner (detached): readings -> /workspace/us4/logs/<tag>.log
set +e
if [ "$1" = "kick" ]; then
  setsid nohup bash /workspace/us4/us4_run.sh > /workspace/us4/logs/matrix.log 2>&1 < /dev/null &
  echo KICKED
  exit 0
fi
V=/workspace/us4/v_probe
M=75; KK=32; NN=2048; DD=3; RR=2.0; DT=fp16

run1() {  # tag bd var lc wu
  local tag=$1 bd=$2 var=$3 lc=$4 wu=$5
  US4_BD=$bd US4_VAR=$var US4_LC=$lc US4_WU=$wu \
    bash /workspace/us4/us4_case.sh inner $V $M $KK $NN $DD $RR $DT $tag > /workspace/us4/logs/$tag.log 2>&1
  echo "DONE $tag"
}

HFILE=/workspace/us4/logs/MATRIX.done
rm -f $HFILE
for b in 1 4 8 12 16 20; do run1 t0_b$b $b 1 5 3; done
run1 t0_b20_cold 20 1 1 0
run1 A_b20 20 1 5 3
run1 B_b20 20 2 5 3
run1 C_b20 20 3 5 3
run1 D_b20 20 4 5 3
run1 D_b19 19 4 5 3
US4_BD=20 US4_VAR=1 US4_LC=5 US4_WU=3 bash /workspace/us4/us4_case.sh inner \
  $V 75 32 8192 3 2.0 fp16 A_thick_b20 > /workspace/us4/logs/A_thick_b20.log 2>&1
echo "DONE A_thick_b20"
US4_BD=20 US4_VAR=4 US4_LC=5 US4_WU=3 bash /workspace/us4/us4_case.sh inner \
  $V 75 32 8192 3 2.0 fp16 D_thick_b20 > /workspace/us4/logs/D_thick_b20.log 2>&1
echo "DONE D_thick_b20"
touch $HFILE
echo "ALL DONE"
