set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
L=/workspace/dsh/lay
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
BASEO=$ASCEND_CUSTOM_OPP_PATH
mkdir -p $L
CELL=$1; ROUNDS=$2; REPS=$3; A=$4; B=$5
FX=$L/fx_$CELL
[ -d $FX ] || FX=/workspace/dsh/wr/ab/fx_$CELL
[ -d $FX ] || { echo "NO FX $FX"; exit 2; }
[ -x $L/driver3 ] || cp /workspace/dsh/wr/ab/driver3 $L/driver3
OUT=$L/ab_${CELL}_${A}_vs_${B}_${ROUNDS}x${REPS}.log
: > $OUT
echo "cell=$CELL fx=$FX rounds=$ROUNDS reps=$REPS A=$A B=$B" >> $OUT
runarm() {
  ARM=$1
  R=$2
  V=/workspace/dsh/variants/$ARM
  I2=$V/install/vendors/customize
  if [ ! -d $I2/op_api/lib ]; then echo "$CELL $ARM r$R NOINST -" >> $OUT; return; fi
  env LD_LIBRARY_PATH=$I2/op_api/lib:$AH/lib64 ASCEND_CUSTOM_OPP_PATH=$I2:$BASEO \
      VAR_NAME=$ARM OUTBIN=$L/out_${ARM}_${CELL}.bin \
      timeout 600 $L/driver3 $FX $REPS > $L/raw_${ARM}_${CELL}.txt 2>&1
  local m
  m=$(sed -n 's/^TIMING.*median=\([0-9.]*\) min=\([0-9.]*\).*/\1 \2/p' $L/raw_${ARM}_${CELL}.txt | head -1)
  local rc
  rc=$(sed -n 's/^RUN rc=\([0-9-]*\) verify=\([A-Za-z]*\) mismatches=\([0-9]*\).*/\1 \2 \3/p' $L/raw_${ARM}_${CELL}.txt | head -1)
  echo "$CELL $ARM r$R $m rc=$rc" >> $OUT
  if [ "$R" = "1" ]; then md5sum $L/out_${ARM}_${CELL}.bin | awk -v a=$ARM '{print "OUTMD5 " a " " $1}' >> $OUT; fi
}
for r in $(seq 1 $ROUNDS); do
  if [ $((r % 2)) -eq 1 ]; then runarm $A $r; runarm $B $r; else runarm $B $r; runarm $A $r; fi
done
echo "--- rows ---"
grep -vE '^(OUTMD5|---|cell=)' $OUT
echo "--- outmd5 ---"
grep -E '^OUTMD5' $OUT
echo "DONE"
