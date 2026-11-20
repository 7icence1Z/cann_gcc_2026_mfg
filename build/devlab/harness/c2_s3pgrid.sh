#!/bin/bash
# c2 — S3' oracle grid: s3p vs baseline. Adds two K=4 dense tags (stronger dose for the
# count-pass early exit) by reusing the A1k/A2k point sets, then 13 tags x 2 variants x 2 passes.
set +e
S=/workspace/dsh/c2
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
BASE=/workspace/dsh/variants
LIB=vendors/customize/op_api/lib/libcust_opapi.so
TAGS="A256 A512 A1k A2k A1kK4 A2kK4 B1k20 B2k20 E512 E1k E2k Z192 U2kE"
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null

echo "== waiting for s3p build =="
for i in $(seq 1 80); do [ -f $S/s3p.build.done ] && break; sleep 3; done
tail -3 $S/logs/s3p.progress

# --- extra dense tags: same points as A1k/A2k, K=4 via argv ---
grep -q '^A1kK4' $S/abcfg.txt || printf "A1kK4\t1024\t4\t4\t4\t256\t0\tdense K=4 (S3p instrument)\n" >> $S/abcfg.txt
grep -q '^A2kK4' $S/abcfg.txt || printf "A2kK4\t2048\t4\t4\t4\t256\t0\tdense K=4 (S3p instrument)\n" >> $S/abcfg.txt
[ -d $S/absweep/A1kK4 ] || cp -r $S/absweep/A1k $S/absweep/A1kK4
[ -d $S/absweep/A2kK4 ] || cp -r $S/absweep/A2k $S/absweep/A2kK4

VARIANTS=""
for V in s3p v373-ntab; do
  [ -f $BASE/$V/install/$LIB ] && VARIANTS="$VARIANTS $V" || echo "  (missing install: $V)"
done
echo "VARIANTS:$VARIANTS"
[ "$(echo $VARIANTS | wc -w)" -ge 2 ] || { echo "NOT ENOUGH INSTALLS"; touch $S/s3pgrid.done; exit 1; }

: > $S/s3p.tsv
for P in 1 2; do
for T in $TAGS; do
  set -- $(grep -E "^$T[[:space:]]" $S/abcfg.txt)
  N=$2; BX=$3; BY=$4; K=$5
  R=$(cat $S/absweep/$T/r.txt 2>/dev/null)
  for V in $VARIANTS; do
    I=$BASE/$V/install/vendors/customize
    OUT=$(LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 ASCEND_CUSTOM_OPP_PATH=$I VAR_NAME=$V \
      timeout 180 $S/driver3 20 $K $N 2 $R $BX $BY 40 $S/absweep/$T fp32 2>&1)
    VER=$(echo "$OUT" | grep -o 'verify=[A-Z]*' | head -1 | cut -d= -f2)
    MIS=$(echo "$OUT" | grep -o 'mismatches=[0-9]*' | head -1 | cut -d= -f2)
    TIM=$(echo "$OUT" | grep -E 'TIMING|median' | head -1)
    printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" "$T" "$P" "$V" "$N" "$BX" "$BY" "$K" "${VER:-NA}" "${MIS:-NA}" "$TIM" >> $S/s3p.tsv
  done
done
echo "pass $P done $(date +%H:%M:%S) rows=$(wc -l < $S/s3p.tsv)" >> $S/logs/s3p.progress
done
echo "== grid done $(date +%H:%M:%S) ==" >> $S/logs/s3p.progress
touch $S/s3pgrid.done
