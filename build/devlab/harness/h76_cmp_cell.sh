#!/bin/bash
# h76 — one fp32 cell of v376-tailfill with mismatch details + the raw out buffer saved,
#       next to the same cell of v373-ntab so the difference is attributable.
set +e
S=/workspace/dsh/bin
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
REP=/workspace/dsh/reports
mkdir -p $REP
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null

M=${1:-75}; KK=${2:-32}; NN=${3:-2048}; DD=${4:-3}; DT=${5:-fp32}
for VN in v373-ntab v376-tailfill; do
  V=/workspace/dsh/variants/$VN
  I=$V/install/vendors/customize
  MD5=$(cut -d' ' -f1 $V/MD5.txt)
  source $I/bin/set_env.bash 2>/dev/null
  export ASCEND_CUSTOM_OPP_PATH=$I
  B=$S/bins/cmp_${DD}_${M}_${KK}_${NN}_${DT}
  mkdir -p $B
  /usr/local/python3.12.16/bin/python3 $S/oracle3.py $M $KK $NN $DD 2.0 $B $DT > $B/oracle.log 2>&1
  R=$(cat $B/r.txt 2>/dev/null || echo 2.0)
  echo "===== $VN  md5=$MD5  r=$R  ($(tail -1 $B/oracle.log)) ====="
  VAR_NAME=$VN VAR_MD5=$MD5 ASCEND_CUSTOM_OPP_PATH=$I \
    LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 OUTBIN=$B/got_$VN.bin \
    timeout 200 $S/driver2 $M $KK $NN $DD $R 20 $B $DT 2>&1 | grep -E '^(VARIANT|LIB|RUN|TIMING|MM|MSG)' | head -16
  echo
done
echo "bins in $B:"; ls -l $B | tail -6
