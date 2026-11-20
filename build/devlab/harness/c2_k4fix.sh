#!/bin/bash
# S3' dose test: regenerate VALID K=4 dense goldens (A1kK4/A2kK4 were copied with A1k's K=16
# ref.bin -> both variants FAIL, my instrument error), then run s3p vs baseline on them.
# Predicted: count pass traverses ~K hits' worth of lanes instead of n/bx.
set +e
S=/workspace/dsh/c2
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
BASE=/workspace/dsh/variants
LIB=vendors/customize/op_api/lib/libcust_opapi.so
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null

echo "== regen K=4 goldens $(date +%H:%M:%S) =="
cd $S
python3 oracle_c2.py 20 4 1024 2 0 4 4 $S/absweep/A1kK4 fp32 256 2>&1 | sed 's/^/A1kK4 /'
python3 oracle_c2.py 20 4 2048 2 0 4 4 $S/absweep/A2kK4 fp32 256 2>&1 | sed 's/^/A2kK4 /'
# K=16 dense reference for a same-session dose ladder (A1k already has one)
echo "== grid =="
: > $S/s3pk4.tsv
for P in 1 2; do
for T in A1kK4 A2kK4; do
  set -- $(grep -E "^$T[[:space:]]" $S/abcfg.txt)
  N=$2; BX=$3; BY=$4; K=$5
  R=$(cat $S/absweep/$T/r.txt)
  for V in s3p v373-ntab; do
    I=$BASE/$V/install/vendors/customize
    OUT=$(LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 ASCEND_CUSTOM_OPP_PATH=$I \
      timeout 180 $S/driver3 20 $K $N 2 $R $BX $BY 40 $S/absweep/$T fp32 2>&1)
    VER=$(echo "$OUT" | grep -o 'verify=[A-Z]*' | head -1 | cut -d= -f2)
    MIS=$(echo "$OUT" | grep -o 'mismatches=[0-9]*' | head -1 | cut -d= -f2)
    TIM=$(echo "$OUT" | grep -E 'TIMING|median' | head -1)
    FL=$(echo "$OUT" | grep -o 'fill[^ ]*' | head -1)
    printf "%s\t%s\t%s\t%s\t%s\t%s\n" "$T" "$P" "$V" "${VER:-NA}" "${MIS:-NA}" "$TIM" >> $S/s3pk4.tsv
  done
done
echo "pass $P $(date +%H:%M:%S)" >> $S/logs/s3p.progress
done
echo "== k4 done $(date +%H:%M:%S) =="
cat $S/s3pk4.tsv
touch $S/s3pk4.done
