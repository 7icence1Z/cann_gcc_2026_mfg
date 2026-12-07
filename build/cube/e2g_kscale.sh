#!/bin/bash
# e2g — 验证机制：k 翻倍 ⇒ 崩点是否随「每核查询数 × k = 4096」半移（k=128 应落在 m≈1536）。
# 仍是 v739（armWorth=false + F2 off）：只走 RadiusGridScan，segGate 由其自身阈值决定。
if [ "$1" != "--inner" ]; then
  setsid nohup bash "$0" --inner > /workspace/dsh/reports/e2g.nohup 2>&1 < /dev/null &
  sleep 2; echo "detached $(date +%H:%M:%S)"; exit 0
fi
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
S=/workspace/dsh/bin
REP=/workspace/dsh/reports
PY=/usr/local/python3.12.16/bin/python3
OUT=$REP/e2g.tsv
PROG=$REP/e2g.progress
rm -f $REP/e2g.done
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
V=/workspace/dsh/variants/v739-probe-f2off
I=$V/install/vendors/customize
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
: > $OUT
printf "tag\tK\tm\trc\tverify\tmm\tmedian_us\n" >> $OUT
echo "=== e2g K-scaling start $(date +%H:%M:%S) ===" > $PROG

SHAPES="
h13k  fp32 2 128 20000  1300 2.0
h15k  fp32 2 128 20000  1500 2.0
h16k  fp32 2 128 20000  1600 2.0
h20k  fp32 2 128 20000  2000 2.0
"
echo "$SHAPES" | while read -r TAG dt D KK NN M RR; do
  [ -z "$TAG" ] && continue
  B=$REP/bins/$TAG
  if [ ! -f $B/manifest.txt ]; then
    rm -rf $B; mkdir -p $B
    $PY $REP/oracle_stream.py $M $KK $NN $D $RR $B $dt >> $PROG 2>&1
  fi
  res=$($S/driver2 $M $KK $NN $D $RR 30 $B $dt 2>&1)
  rc=$(echo "$res" | sed -n 's/.*RUN rc=\([0-9-]*\).*/\1/p')
  ver=$(echo "$res" | sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
  mm=$(echo "$res" | sed -n 's/.*mismatches=\([0-9-]*\).*/\1/p')
  med=$(echo "$res" | sed -n 's/.*median=\([0-9.]*\).*/\1/p')
  printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\n" "$TAG" "$KK" "$M" "${rc:-NA}" "${ver:-NA}" "${mm:-NA}" "${med:-NA}" >> $OUT
  echo "  [$TAG K=$KK m=$M] rc=${rc:-NA} ${ver:-NA} med=${med:-NA}" >> $PROG
done
echo "=== e2g done $(date +%H:%M:%S) ===" >> $PROG
touch $REP/e2g.done
