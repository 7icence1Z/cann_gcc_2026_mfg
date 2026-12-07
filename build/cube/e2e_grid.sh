#!/bin/bash
# e2d — v739(armWorth=false 且 F2 桶臂编掉) 在 e2c 已崩的 shape 上重跑，判越界归属。
if [ "$1" != "--inner" ]; then
  setsid nohup bash "$0" --inner > /workspace/dsh/reports/e2e.nohup 2>&1 < /dev/null &
  sleep 2; echo "detached $(date +%H:%M:%S)"; exit 0
fi
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
S=/workspace/dsh/bin
REP=/workspace/dsh/reports
OUT=$REP/e2e.tsv
PROG=$REP/e2e.progress
rm -f $REP/e2e.done
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
V=/workspace/dsh/variants/v740-probe-grid
I=$V/install/vendors/customize
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
: > $OUT
printf "tag\tarm\tdt\tD\tK\tn\tm\tr\trc\tverify\tmm\tmedian_us\tmin_us\n" >> $OUT
echo "=== e2e v740 (grid + segGate off) start $(date +%H:%M:%S) ===" > $PROG

SHAPES="
k3k   fp32 2 64 20000  3000 2.0
k45k  fp32 2 64 20000  4500 2.0
k6k   fp32 2 64 20000  6000 2.0
k8k   fp32 2 64 20000  8000 2.0
k12k  fp32 2 64 20000 12000 2.0
k22k  fp32 2 64 20000 22000 2.0
s6k   fp32 2 64 20000  6000 0.1
c5m13 fp16 3 64 61440  1275 2.0
c5m51 fp16 3 64 61440  5100 2.0
c5s51 fp16 3 64 61440  5100 0.15
c6m12 fp32 2 32  6000 12000 0.5
"
echo "$SHAPES" | while read -r TAG dt D KK NN M RR; do
  [ -z "$TAG" ] && continue
  B=$REP/bins/$TAG
  res=$($S/driver2 $M $KK $NN $D $RR 40 $B $dt 2>&1)
  rc=$(echo "$res" | sed -n 's/.*RUN rc=\([0-9-]*\).*/\1/p')
  ver=$(echo "$res" | sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
  mm=$(echo "$res" | sed -n 's/.*mismatches=\([0-9-]*\).*/\1/p')
  med=$(echo "$res" | sed -n 's/.*median=\([0-9.]*\).*/\1/p')
  mn=$(echo "$res" | sed -n 's/.*min=\([0-9.]*\).*/\1/p')
  printf "%s\tv739\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" \
    "$TAG" "$dt" "$D" "$KK" "$NN" "$M" "$RR" "${rc:-NA}" "${ver:-NA}" "${mm:-NA}" "${med:-NA}" "${mn:-NA}" >> $OUT
  echo "  [$TAG] rc=${rc:-NA} ${ver:-NA} mm=${mm:-NA} med=${med:-NA}" >> $PROG
done
echo "=== e2d done $(date +%H:%M:%S) ===" >> $PROG
touch $REP/e2e.done
