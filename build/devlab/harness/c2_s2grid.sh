#!/bin/bash
# c2 — oracle grid for s2ub, 2-pass round-robin against the installed baseline (same session).
# Writes $S/s2.tsv:  tag pass variant n bx by K verify mismatches <TIMING line>
set +e
S=/workspace/dsh/c2
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
BASE=/workspace/dsh/variants
TAGS="A128 A192 A256 A384 A512 A1k A2k B1k20 B2k20 E512 E1k E2k Z192 Z512 U2kE"
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null

echo "== waiting for build ==" 
for i in $(seq 1 60); do
  [ -f $S/s2.build.done ] && break
  sleep 3
done
cat $S/logs/s2.progress
echo "== installed variants =="
ls $BASE 2>/dev/null | tr '\n' ' '; echo

VARIANTS=""
[ -f $BASE/s2ub/install/vendors/customize/op_api/lib/libcust_opapi.so ] && VARIANTS="$VARIANTS s2ub"
if [ -f $BASE/v373-ntab/install/vendors/customize/op_api/lib/libcust_opapi.so ]; then
  VARIANTS="$VARIANTS v373-ntab"
else
  echo "!! WARNING: baseline v373-ntab not installed -> no same-session A/B !!"
fi
echo "VARIANTS:$VARIANTS"
if [ -z "$VARIANTS" ]; then echo "NO INSTALLS"; touch $S/s2grid.done; exit 1; fi

: > $S/s2.tsv
for P in 1 2; do
for T in $TAGS; do
  L=$(grep -E "^$T[[:space:]]" $S/abcfg.txt)
  set -- $L
  N=$2; BX=$3; BY=$4; K=$5
  R=$(cat $S/absweep/$T/r.txt 2>/dev/null)
  for V in $VARIANTS; do
    I=$BASE/$V/install/vendors/customize
    OUT=$(LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 ASCEND_CUSTOM_OPP_PATH=$I VAR_NAME=$V \
      timeout 180 $S/driver3 20 $K $N 2 $R $BX $BY 40 $S/absweep/$T fp32 2>&1)
    VER=$(echo "$OUT" | grep -o 'verify=[A-Z]*' | head -1 | cut -d= -f2)
    MIS=$(echo "$OUT" | grep -o 'mismatches=[0-9]*' | head -1 | cut -d= -f2)
    TIM=$(echo "$OUT" | grep -E 'TIMING|median' | head -1)
    printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" "$T" "$P" "$V" "$N" "$BX" "$BY" "$K" "${VER:-NA}" "${MIS:-NA}" "$TIM" >> $S/s2.tsv
  done
done
echo "pass $P done $(date +%H:%M:%S)" >> $S/logs/s2.progress
done

# fp16 probe: does this driver even have an fp16 golden?  (c8 transfer evidence)
I=$BASE/s2ub/install/vendors/customize
OUT=$(LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 ASCEND_CUSTOM_OPP_PATH=$I VAR_NAME=s2ub_fp16 \
  timeout 180 $S/driver3 20 16 512 2 $(cat $S/absweep/E512/r.txt) 1 4 20 $S/absweep/E512 fp16 2>&1)
echo "FP16PROBE: $(echo "$OUT" | grep -E 'verify|mismatch|TIMING|rc=' | tr '\n' ' ')" >> $S/logs/s2.progress
echo "== grid done $(date +%H:%M:%S) ==" >> $S/logs/s2.progress
touch $S/s2grid.done
