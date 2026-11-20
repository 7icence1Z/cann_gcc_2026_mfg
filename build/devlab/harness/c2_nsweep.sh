#!/bin/bash
# c8 ROUTING ADJUDICATION (no judge shot): sweep n across the `a.n >= 256` arm gate on the
# c8-like shape (m=20 K=16 D=2 bx=1 by=4 fp16). The gate at radius.cpp L1245 is
#   if (FP16 && (!a.seg || a.bx == 1) && a.n >= 256) { grid arm ... else gate arm }
# and below it L1259 `!a.seg && a.qblk > 0` -> RadiusRunRangeBlocked, L1333 -> RadiusScanQuery.
# If the arm really engages at n==256 there must be a large DROP in T at the 255->256 step;
# if T(n) is smooth through 256, c8-like shapes are NOT on the vector arm and
# c2.md §8 ("c8 在向量臂") is void.
set +e
S=/workspace/dsh/c2
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
BASE=/workspace/dsh/variants
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
cd $S
mkdir -p $S/logs
NS="200 240 255 256 320 400 512 1024"

echo "== gen goldens $(date +%H:%M:%S) =="
for N in $NS; do
  mkdir -p $S/nsweep/N$N
  python3 oracle_c2.py 20 16 $N 2 0 1 4 $S/nsweep/N$N fp16 64 2>&1 | sed "s/^/N$N /"
done
echo "== goldens done $(date +%H:%M:%S) =="

: > $S/nsweep.tsv
I=$BASE/v373-ntab/install/vendors/customize
for REP in 1 2; do
for N in $NS; do
  R=$(cat $S/nsweep/N$N/r.txt 2>/dev/null)
  OUT=$(LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 ASCEND_CUSTOM_OPP_PATH=$I \
    timeout 180 $S/driver3 20 16 $N 2 $R 1 4 40 $S/nsweep/N$N fp16 2>&1)
  VER=$(echo "$OUT" | grep -o 'verify=[A-Z]*' | head -1 | cut -d= -f2)
  MIS=$(echo "$OUT" | grep -o 'mismatches=[0-9]*' | head -1 | cut -d= -f2)
  TIM=$(echo "$OUT" | grep -E 'TIMING|median' | head -1)
  RC=$(echo "$OUT" | grep -o 'RUN rc=[0-9-]*' | head -1)
  printf "n=%-5s rep%s r=%-8s %s %s %s\n" "$N" "$REP" "$R" "${VER:-NA}" "${MIS:-NA}" "${TIM:-$RC}" | tee -a $S/nsweep.tsv
done
echo "pass $REP $(date +%H:%M:%S)" >> $S/logs/nsweep.progress
done
echo "== nsweep done $(date +%H:%M:%S) =="
sort -t= -k2 -n $S/nsweep.tsv
touch $S/nsweep.done
