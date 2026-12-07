#!/bin/bash
# e2c — 两臂对撞：v737(armWorth=false -> RadiusGridScan) vs v738(armWorth=true -> RadiusQueryCells)
# 同一批 oracle bins 喂两臂（同 seed、同输入），40 reps 中位数。
if [ "$1" != "--inner" ]; then
  mkdir -p /workspace/dsh/reports
  setsid nohup bash "$0" --inner > /workspace/dsh/reports/e2c.nohup 2>&1 < /dev/null &
  sleep 2; echo "detached $(date +%H:%M:%S)"; exit 0
fi
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
S=/workspace/dsh/bin
REP=/workspace/dsh/reports
PY=/usr/local/python3.12.16/bin/python3
OUT=$REP/e2c.tsv
PROG=$REP/e2c.progress
rm -f $REP/e2c.done
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
: > $OUT
printf "tag\tarm\tdt\tD\tK\tn\tm\tr\trc\tverify\tmm\tmedian_us\tmin_us\n" >> $OUT
echo "=== e2c start $(date +%H:%M:%S) ===" > $PROG

# ---- 形状表：tag dt D K n m r ----
SHAPES="
k3k   fp32 2 64 20000  3000 2.0
k45k  fp32 2 64 20000  4500 2.0
k6k   fp32 2 64 20000  6000 2.0
k8k   fp32 2 64 20000  8000 2.0
k12k  fp32 2 64 20000 12000 2.0
k22k  fp32 2 64 20000 22000 2.0
s6k   fp32 2 64 20000  6000 0.1
s12k  fp32 2 64 20000 12000 0.1
c5m13 fp16 3 64 61440  1275 2.0
c5m51 fp16 3 64 61440  5100 2.0
c5s51 fp16 3 64 61440  5100 0.15
c6m12 fp32 2 32  6000 12000 0.5
"

echo "--- phase 1: oracle bins ---" >> $PROG
echo "$SHAPES" | while read -r TAG dt D KK NN M RR; do
  [ -z "$TAG" ] && continue
  B=$REP/bins/$TAG
  rm -rf $B; mkdir -p $B
  $PY $REP/oracle_stream.py $M $KK $NN $D $RR $B $dt >> $PROG 2>&1
done

echo "--- phase 2: two arms ---" >> $PROG
for VN in v737-probe-armoff v738-probe-arman; do
  V=/workspace/dsh/variants/$VN
  I=$V/install/vendors/customize
  export ASCEND_CUSTOM_OPP_PATH=$I
  export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  echo "  ARMDIR $VN  so=$(ls $I/op_api/lib/libcust_opapi.so 2>/dev/null | wc -l)" >> $PROG
  echo "$SHAPES" | while read -r TAG dt D KK NN M RR; do
    [ -z "$TAG" ] && continue
    B=$REP/bins/$TAG
    start=$(date +%s)
    res=$($S/driver2 $M $KK $NN $D $RR 40 $B $dt 2>&1)
    rc=$(echo "$res" | sed -n 's/.*RUN rc=\([0-9-]*\).*/\1/p')
    ver=$(echo "$res" | sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
    mm=$(echo "$res" | sed -n 's/.*mismatches=\([0-9-]*\).*/\1/p')
    med=$(echo "$res" | sed -n 's/.*median=\([0-9.]*\).*/\1/p')
    mn=$(echo "$res" | sed -n 's/.*min=\([0-9.]*\).*/\1/p')
    printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" \
      "$TAG" "$VN" "$dt" "$D" "$KK" "$NN" "$M" "$RR" "${rc:-NA}" "${ver:-NA}" "${mm:-NA}" "${med:-NA}" "${mn:-NA}" >> $OUT
    echo "  [$VN $TAG] rc=${rc:-NA} ${ver:-NA} mm=${mm:-NA} med=${med:-NA}" >> $PROG
  done
done

echo "=== e2c done $(date +%H:%M:%S) ===" >> $PROG
touch $REP/e2c.done
