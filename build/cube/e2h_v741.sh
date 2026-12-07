#!/bin/bash
# e2h — v741 验收：目标格（应 ≈ v740）与非目标格（应 ≈ v735）双向核对。
if [ "$1" != "--inner" ]; then
  setsid nohup bash "$0" --inner > /workspace/dsh/reports/e2h.nohup 2>&1 < /dev/null &
  sleep 2; echo "detached $(date +%H:%M:%S)"; exit 0
fi
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
S=/workspace/dsh/bin
REP=/workspace/dsh/reports
PY=/usr/local/python3.12.16/bin/python3
OUT=$REP/e2h.tsv
PROG=$REP/e2h.progress
rm -f $REP/e2h.done
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
V=/workspace/dsh/variants/v741-gridnocheck
I=$V/install/vendors/customize
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
: > $OUT
printf "tag\tkind\trc\tverify\tmm\tmedian_us\n" >> $OUT
echo "=== e2h v741 start $(date +%H:%M:%S) ===" > $PROG

# tag kind dt D K n m r
SHAPES="
k8k   target fp32 2 64 20000  8000 2.0
c5m51 target fp16 3 64 61440  5100 2.0
k3k   same   fp32 2 64 20000  3000 2.0
c5m13 same   fp16 3 64 61440  1275 2.0
c6m12 same   fp32 2 32  6000 12000 0.5
"
echo "$SHAPES" | while read -r TAG KIND dt D KK NN M RR; do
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
  printf "%s\t%s\t%s\t%s\t%s\t%s\n" "$TAG" "$KIND" "${rc:-NA}" "${ver:-NA}" "${mm:-NA}" "${med:-NA}" >> $OUT
  echo "  [$TAG $KIND] rc=${rc:-NA} ${ver:-NA} mm=${mm:-NA} med=${med:-NA}" >> $PROG
done
echo "=== e2h done $(date +%H:%M:%S) ===" >> $PROG
touch $REP/e2h.done
