#!/bin/bash
# e2f — 定 `segGate` 崩溃边界：n=20000 k=64 D=2 dense，m 从 2500 扫到 4000。
# 用 v739（armWorth=false + F2 off）——它只走 RadiusGridScan，崩/不崩直接反映段压实路径。
if [ "$1" != "--inner" ]; then
  setsid nohup bash "$0" --inner > /workspace/dsh/reports/e2f.nohup 2>&1 < /dev/null &
  sleep 2; echo "detached $(date +%H:%M:%S)"; exit 0
fi
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
S=/workspace/dsh/bin
REP=/workspace/dsh/reports
PY=/usr/local/python3.12.16/bin/python3
OUT=$REP/e2f.tsv
PROG=$REP/e2f.progress
rm -f $REP/e2f.done
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
V=/workspace/dsh/variants/v739-probe-f2off
I=$V/install/vendors/customize
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
: > $OUT
printf "tag\tm\trc\tverify\tmm\tmedian_us\n" >> $OUT
echo "=== e2f boundary start $(date +%H:%M:%S) ===" > $PROG

SHAPES="
k25k  fp32 2 64 20000  2500 2.0
k27k  fp32 2 64 20000  2700 2.0
k31k  fp32 2 64 20000  3100 2.0
k33k  fp32 2 64 20000  3300 2.0
k36k  fp32 2 64 20000  3600 2.0
k40k  fp32 2 64 20000  4000 2.0
"
echo "$SHAPES" | while read -r TAG dt D KK NN M RR; do
  [ -z "$TAG" ] && continue
  B=$REP/bins/$TAG
  if [ ! -f $B/manifest.txt ]; then
    rm -rf $B; mkdir -p $B
    $PY $REP/oracle_stream.py $M $KK $NN $D $RR $B $dt >> $PROG 2>&1
  fi
  res=$($S/driver2 $M $KK $NN $D $RR 40 $B $dt 2>&1)
  rc=$(echo "$res" | sed -n 's/.*RUN rc=\([0-9-]*\).*/\1/p')
  ver=$(echo "$res" | sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
  mm=$(echo "$res" | sed -n 's/.*mismatches=\([0-9-]*\).*/\1/p')
  med=$(echo "$res" | sed -n 's/.*median=\([0-9.]*\).*/\1/p')
  printf "%s\t%s\t%s\t%s\t%s\t%s\n" "$TAG" "$M" "${rc:-NA}" "${ver:-NA}" "${mm:-NA}" "${med:-NA}" >> $OUT
  echo "  [$TAG m=$M] rc=${rc:-NA} ${ver:-NA} med=${med:-NA}" >> $PROG
done
echo "=== e2f done $(date +%H:%M:%S) ===" >> $PROG
touch $REP/e2f.done
