#!/bin/bash
# c2 — 3-way oracle grid (s2u vs s2ub vs baseline), 2 passes, same session.
# s2u.tsv:  tag pass variant n bx by K verify mismatches <TIMING line>
set +e
S=/workspace/dsh/c2
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
BASE=/workspace/dsh/variants
LIB=vendors/customize/op_api/lib/libcust_opapi.so
TAGS="A128 A192 A256 A384 A512 A1k A2k B1k20 B2k20 E512 E1k E2k Z192 Z512 U2kE"
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null

echo "== waiting for s2u build =="
for i in $(seq 1 80); do
  [ -f $S/s2u.build.done ] && break
  sleep 3
done
tail -3 $S/logs/s2u.progress

VARIANTS=""
for V in s2u s2ub v373-ntab; do
  if [ -f $BASE/$V/install/$LIB ]; then VARIANTS="$VARIANTS $V"; else echo "  (missing install: $V)"; fi
done
echo "VARIANTS:$VARIANTS"
if [ "$(echo $VARIANTS | wc -w)" -lt 2 ]; then echo "NOT ENOUGH INSTALLS"; touch $S/s2ugrid.done; exit 1; fi

: > $S/s2u.tsv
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
    printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" "$T" "$P" "$V" "$N" "$BX" "$BY" "$K" "${VER:-NA}" "${MIS:-NA}" "$TIM" >> $S/s2u.tsv
  done
done
echo "pass $P done $(date +%H:%M:%S) rows=$(wc -l < $S/s2u.tsv)" >> $S/logs/s2u.progress
done
echo "== grid done $(date +%H:%M:%S) ==" >> $S/logs/s2u.progress
touch $S/s2ugrid.done
