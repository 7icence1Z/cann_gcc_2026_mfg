#!/bin/bash
# h71 — A/B runner: for each variant × shape, build the oracle bins, run the shared driver2,
# append one TSV line. Runs detached (each launch is ~10 s, 16 launches >> proxy limit).
#
#   P1b: m=75 K=32 D=3, n in {256,1024,2048}, fp32 + fp16  -> write-end share of c1/c7
#   P4 : fp16 D=3 K=64 n=131072, m in {64,128}             -> c5-like target baseline
set +e
S=/workspace/dsh/bin
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
REP=/workspace/dsh/reports
mkdir -p $REP $S/bins
OUT=$REP/ab.tsv
PROG=$REP/ab.progress
VARIANTS="v373-ntab v376-tailfill"
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null

: > $OUT
printf "variant\tmd5\tD\tm\tK\tn\tdtype\tactual_r\trc\tverify\tmismatches\tmedian_us\tmin_us\tmean_us\n" >> $OUT
echo "=== AB start $(date +%H:%M:%S) ===" > $PROG

run_one() {
  VN=$1; m=$2; K=$3; n=$4; D=$5; dt=$6
  V=/workspace/dsh/variants/$VN
  I=$V/install/vendors/customize
  MD5=$(cut -d' ' -f1 $V/MD5.txt)
  B=$S/bins/${VN}_${dt}_${D}_${m}_${K}_${n}
  mkdir -p $B
  o=$(/usr/local/python3.12.16/bin/python3 $S/oracle3.py $m $K $n $D 2.0 $B $dt 2>&1 | tail -1)
  R=$(cat $B/r.txt 2>/dev/null || echo 2.0)
  res=$(VAR_NAME=$VN VAR_MD5=$MD5 \
        ASCEND_CUSTOM_OPP_PATH=$I \
        LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 \
        timeout 300 $S/driver2 $m $K $n $D $R 30 $B $dt 2>&1)
  rc=$(echo "$res" | sed -n 's/.*RUN rc=\([0-9-]*\).*/\1/p')
  ver=$(echo "$res" | sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
  mm=$(echo "$res" | sed -n 's/.*mismatches=\([0-9-]*\).*/\1/p')
  med=$(echo "$res" | sed -n 's/.*median=\([0-9.]*\).*/\1/p')
  mn=$(echo "$res" | sed -n 's/.*min=\([0-9.]*\).*/\1/p')
  me=$(echo "$res" | sed -n 's/.*mean=\([0-9.]*\).*/\1/p')
  lib=$(echo "$res" | sed -n 's/^LIB aclnnRadius from //p')
  printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" \
    "$VN" "$MD5" "$D" "$m" "$K" "$n" "$dt" "$R" "${rc:-NA}" "${ver:-NA}" "${mm:-NA}" "${med:-NA}" "${mn:-NA}" "${me:-NA}" >> $OUT
  echo "[$VN $dt D=$D m=$m K=$K n=$n] rc=${rc:-NA} ${ver:-NA} mm=${mm:-NA} med=${med:-NA} min=${mn:-NA}" >> $PROG
  echo "    oracle: $o" >> $PROG
  echo "    lib:    $lib" >> $PROG
  if [ "${rc:-1}" != "0" ]; then
    echo "$res" | grep -E 'MSG:' | head -2 >> $PROG
  fi
}

for VN in $VARIANTS; do
  if [ ! -f /workspace/dsh/variants/$VN/MD5.txt ]; then
    echo "SKIP $VN (not built)" >> $PROG; continue
  fi
  # --- P1b: c1/c7-like profile, write-end share ---
  for n in 256 1024 2048; do
    for dt in fp32 fp16; do
      run_one $VN 75 32 $n 3 $dt
    done
  done
  # --- P4: c5-like profile ---
  for m in 64 128; do
    run_one $VN $m 64 131072 3 fp16
  done
done

echo "=== AB done $(date +%H:%M:%S) ===" >> $PROG
touch $REP/ab.done
