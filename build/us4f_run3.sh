#!/bin/bash
# us4 blockDim sweep on the FULL kernel (c1 shape, thin path) -> B* 实测
set +e
if [ "$1" = "kick" ]; then
  setsid nohup bash /workspace/us4/us4_run3.sh > /workspace/us4/logs/matrix3.log 2>&1 < /dev/null &
  echo KICKED
  exit 0
fi
V=/workspace/us4/v_probe
M=75; KK=32; NN=2048; DD=3; RR=2.0; DT=fp16
run1() {
  local tag=$1 bd=$2 lc=$3
  US4_BD=$bd US4_VAR=4 US4_LC=$lc US4_WU=3 \
    bash /workspace/us4/us4_case.sh inner $V $M $KK $NN $DD $RR $DT $tag > /workspace/us4/logs/$tag.log 2>&1
  echo "DONE $tag"
}
for b in 2 3 4 5 6 8 10 12 16; do run1 Dsweep_b$b $b 5; done
echo ALLDONE3
