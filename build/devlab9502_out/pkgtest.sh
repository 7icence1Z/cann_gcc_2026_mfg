#!/bin/bash
# pkgtest.sh <tag> -- one-shot precision sweep over all 8 calibration cells on 910B3
set +e
R=/workspace/run_9502
REP=$R/reports/prep
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
TAG=$1
V=$R/inst/$TAG
I=$V/install/vendors/customize
if [ ! -d "$I" ]; then
  echo "NO_INSTALL $I"
  exit 1
fi
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
OUT=$R/reports/pkg/$TAG
mkdir -p $OUT
LOG=$OUT/pkgtest.log
: > $LOG
one() {
  C=$1; B=$2; DT=$3; MM=$4; KK=$5; NN=$6; D=$7; RR=$8; IG=$9; RP=${10:-5}
  $R/bin/driver3 $MM $KK $NN $D $RR $RP $B $DT $IG > $OUT/$C.log 2>&1
  echo "CELL $C :: $(grep -E '^RUN' $OUT/$C.log) :: $(grep -E '^TIMING' $OUT/$C.log | sed -e 's/TIMING n=[0-9]* //')" >> $LOG
}
# --- us line (20-block class) ---
one c1  $R/reports/v2154_lattH/bins/c1  fp32 75  32 1024 3 1.0 0
one c7  $R/reports/v2154_lattH/bins/c7  fp16 75  32 1024 3 1.0 0
one c8  $R/reports/v2154_lattH/bins/c8  fp16 160 32 1024 2 1.0 0
one c2  $R/reports/lattJ/bins/c2a12      fp32 160 32 1024 2 0.12 0
# --- c6 line ---
one c6  $REP/bins/c6p                    fp32 1024 24 4096 2 0.12 0
# --- c4 / c5 line (judge-scale n) ---
one c4n16k $R/reports/prep/sweep3/e_m448n16k  fp32 448 64 16384 2 0.6 0
one c4n2k  $REP/bins/c4p                      fp32 1024 64 2048 2 0.12 0
one c5n64k $R/reports/prep/sweep2/c_m512n61k  fp16 512 32 61440 3 1.6 0
cat $LOG
