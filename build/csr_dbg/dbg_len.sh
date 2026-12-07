#!/bin/bash
set +e
R=/workspace/run_9502
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=$R/inst/v2325_b4/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
F=$R/reports/dbgB
mkdir -p $F
gen() {
  local NAME=$1 MM=$2 KK=$3 NN=$4 DD=$5 RR=$6 DT=$7
  mkdir -p "$F/$NAME"
  if [ ! -f "$F/$NAME/x.bin" ]; then
    python3 -B $R/oracle_s.py $MM $KK $NN $DD $RR "$F/$NAME" $DT 1 1 0 batch 0 1.0 > /dev/null 2>&1
  fi
}
for spec in "s1 1024 64 16384 2 0.26 fp32" "s2 512 64 16384 2 0.26 fp32" "s3 2560 64 16384 2 0.26 fp32" "s4 4096 64 16384 2 0.26 fp32" "s5 640 64 16384 2 0.26 fp32"; do
  set -- $spec
  gen $1 $2 $3 $4 $5 $6 $7
  echo "@@ $1 m=$2 k=$3 n=$4 D=$5 dt=$7"
  ls -l $F/$1 2>/dev/null | head -3
done
echo "=== runs ==="
for spec in "s1 1024 64 16384 2 0.26 fp32" "s2 512 64 16384 2 0.26 fp32" "s3 2560 64 16384 2 0.26 fp32" "s5 640 64 16384 2 0.26 fp32" "s4 4096 64 16384 2 0.26 fp32"; do
  set -- $spec
  $R/bin/driver3 $2 $3 $4 $5 $6 5 $F/$1 $7 0 > $F/$1.log 2>&1
  echo "$1 :: $(grep -a -E '^RUN' $F/$1.log)"
done
