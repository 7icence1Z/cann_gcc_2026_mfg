#!/bin/bash
# prep.sh <tag|gen> -- pre-build fixtures + baseline driver readings for the 4 overnight lines
set +e
R=/workspace/run_9502
REP=$R/reports/prep
PY=/usr/local/python3.12.16/bin/python3
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
mkdir -p $REP/bins
gen() {
  C=$1; DT=$2; D=$3; KK=$4; NN=$5; MM=$6; RR=$7; G=$8; S=$9
  B=$REP/bins/$C
  rm -rf $B
  mkdir -p $B
  $PY $R/oracle_s.py $MM $KK $NN $D $RR $B $DT 1 1 0 all $G $S
}
runone() {
  TAG=$1; C=$2; DT=$3; D=$4; KK=$5; NN=$6; MM=$7; RR=$8
  V=$R/inst/$TAG
  I=$V/install/vendors/customize
  source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
  source $I/bin/set_env.bash 2>/dev/null
  export ASCEND_CUSTOM_OPP_PATH=$I
  export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  LOG=$REP/$TAG.$C.log
  $R/bin/driver3 $MM $KK $NN $D $RR 5 $REP/bins/$C $DT 0 > $LOG 2>&1
  echo "$TAG $C: $(grep -E '^RUN|^TIMING' $LOG | tr '\n' ' ')"
}
if [ "$1" = "gen" ]; then
  gen c4p   fp32 2 64 2048 1024 0.12 30 0.1
  gen c4m   fp32 2 64 4096 896  0.12 30 0.1
  gen c5p   fp16 3 32 8192 1024 0.12 30 0.1
  gen c6p   fp32 2 24 4096 1024 0.12 30 0.1
  gen c3p   fp16 2 64 6144 1024 0.12 30 0.1
  echo "=== gen done ==="
  exit 0
fi
TAG=$1
runone $TAG c4p fp32 2 64 2048 1024 0.12
runone $TAG c4m fp32 2 64 4096 896  0.12
runone $TAG c5p fp16 3 32 8192 1024 0.12
runone $TAG c6p fp32 2 24 4096 1024 0.12
runone $TAG c3p fp16 2 64 6144 1024 0.12
