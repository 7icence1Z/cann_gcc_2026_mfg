#!/bin/bash
# S3' x fp16 (c8 transfer): does the early exit work on the FP16 instantiation, including the
# bx=1 shape that routes c8 (bx=1, by>1 => seg=true => probe path with the whole array as window)?
# H1k16 = fp16 dense K=16 bx=4 ; H1kK4 = fp16 dense K=4 bx=4 ; Hc8 = fp16 dense K=16 bx=1 by=4
set +e
S=/workspace/dsh/c2
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
BASE=/workspace/dsh/variants
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
cd $S

echo "== gen fp16 sweeps $(date +%H:%M:%S) =="
mkdir -p $S/absweep/H1k16 $S/absweep/H1kK4 $S/absweep/Hc8
python3 oracle_c2.py 20 16 1024 2 0 4 4 $S/absweep/H1k16 fp16 256 2>&1 | sed 's/^/H1k16 /'
python3 oracle_c2.py 20 4  1024 2 0 4 4 $S/absweep/H1kK4 fp16 256 2>&1 | sed 's/^/H1kK4 /'
python3 oracle_c2.py 20 16 1024 2 0 1 4 $S/absweep/Hc8   fp16 256 2>&1 | sed 's/^/Hc8   /'

echo "== fp16 grid =="
: > $S/s3ph.tsv
for P in 1 2; do
for T in H1k16:16:4:4:4 H1kK4:4:4:4:4 Hc8:16:1:4:4; do
  TAG=${T%%:*}; R1=${T#*:}; K=${R1%%:*}; R2=${R1#*:}; BX=${R2%%:*}; R3=${R2#*:}; BY=${R3%%:*}
  R=$(cat $S/absweep/$TAG/r.txt)
  for V in s3p v373-ntab; do
    I=$BASE/$V/install/vendors/customize
    OUT=$(LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 ASCEND_CUSTOM_OPP_PATH=$I \
      timeout 180 $S/driver3 20 $K 1024 2 $R $BX $BY 40 $S/absweep/$TAG fp16 2>&1)
    VER=$(echo "$OUT" | grep -o 'verify=[A-Z]*' | head -1 | cut -d= -f2)
    MIS=$(echo "$OUT" | grep -o 'mismatches=[0-9]*' | head -1 | cut -d= -f2)
    TIM=$(echo "$OUT" | grep -E 'TIMING|median' | head -1)
    RC=$(echo "$OUT" | grep -o 'RUN rc=[0-9-]*' | head -1)
    printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\n" "$TAG" "$P" "$V" "${VER:-NA}" "${MIS:-NA}" "${RC:-NA}" "$TIM" >> $S/s3ph.tsv
  done
done
echo "pass $P $(date +%H:%M:%S)" >> $S/logs/s3p.progress
done
echo "== fp16 done $(date +%H:%M:%S) =="
cat $S/s3ph.tsv
touch $S/s3ph.done
