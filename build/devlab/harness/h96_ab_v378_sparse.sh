#!/bin/bash
# h96 — sparse (c1-like) n-sweep for v378 vs v373, plus the K=63 cell.
# P4 dense (fill=1.0) measured the pure size penalty; c1 actually has 2109/2400 empty slots,
# so the tail-fill path fires there and the sparse setting is the honest one.
set +e
S=/workspace/dsh/bin
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
REP=/workspace/dsh/reports
mkdir -p $REP
source /workspace/dsh/bin/npu.sh
npu_acquire ab-v378-sparse > /tmp/npu.acq 2>&1 || exit 1
cat /tmp/npu.acq

OUT=$REP/ab378s.tsv
PROG=$REP/ab378s.progress
VARIANTS="v373-ntab v378-p6tail"
REPS=${REPS:-30}
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null

printf "grp\tvariant\tmd5\tko\tD\tm\tK\tn\tdtype\tfill\trc\tverify\tmismatches\tmedian_us\tmin_us\tmean_us\tratio_med\tratio_min\toutmd5\tslots_empty\n" > $OUT
echo "=== ab378 sparse start $(date +%H:%M:%S) ===" > $PROG
npu_fp >> $PROG

cell() {   # grp m K n D dt fill
  G=$1; M=$2; KK=$3; NN=$4; DD=$5; DT=$6; FL=$7
  B=$S/bins/v378s_${DT}_${DD}_${M}_${KK}_${NN}_${FL}
  mkdir -p $B
  if [ ! -s $B/ref.bin ]; then
    /usr/local/python3.12.16/bin/python3 $S/oracle4.py $M $KK $NN $DD 0.0 $B $DT $FL > $B/oracle.log 2>&1
  fi
  R=$(cat $B/r.txt 2>/dev/null || echo 2.0)
  OL=$(tail -1 $B/oracle.log)
  EMP=$(echo "$OL" | sed -n 's/.*fill=\([0-9.]*\).*/\1/p')
  EMPT=$(awk "BEGIN{printf \"%d\", $M*$KK*(1-$EMP)}" 2>/dev/null)
  echo "[G=$G $DT D=$DD m=$M K=$KK n=$NN fill=$FL r=$R empty_slots=$EMPT] $OL" >> $PROG
  bm=""; bn=""
  for VN in $VARIANTS; do
    V=/workspace/dsh/variants/$VN
    I=$V/install/vendors/customize
    MD5=$(cut -d' ' -f1 $V/MD5.txt)
    KO=$(md5sum $I/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o 2>/dev/null | cut -c1-8 | tr '\n' ',')
    OMD5="-"
    npu_fp >> $PROG
    res=$(VAR_NAME=$VN VAR_MD5=$MD5 ASCEND_CUSTOM_OPP_PATH=$I \
          LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 OUTBIN=$B/out_$VN.bin \
          timeout 900 $S/driver2 $M $KK $NN $DD $R $REPS $B $DT 2>&1)
    rc=$(echo "$res" | sed -n 's/.*RUN rc=\([0-9-]*\).*/\1/p')
    ver=$(echo "$res" | sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
    mm=$(echo "$res" | sed -n 's/.*mismatches=\([0-9-]*\).*/\1/p')
    med=$(echo "$res" | sed -n 's/.*median=\([0-9.]*\).*/\1/p')
    mn=$(echo "$res" | sed -n 's/.*min=\([0-9.]*\).*/\1/p')
    me=$(echo "$res" | sed -n 's/.*mean=\([0-9.]*\).*/\1/p')
    [ -s $B/out_$VN.bin ] && OMD5=$(md5sum $B/out_$VN.bin | cut -c1-8)
    rmed=""; rmin=""
    if [ -n "$bm" ] && [ -n "$med" ]; then rmed=$(awk "BEGIN{printf \"%.3f\", $med/$bm}"); fi
    if [ -n "$bn" ] && [ -n "$mn" ];  then rmin=$(awk "BEGIN{printf \"%.3f\", $mn/$bn}");  fi
    [ -z "$bm" ] && { bm=$med; bn=$mn; }
    printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" \
      "$G" "$VN" "$MD5" "${KO:0:8}" "$DD" "$M" "$KK" "$NN" "$DT" "$FL" \
      "${rc:-NA}" "${ver:-NA}" "${mm:-NA}" "${med:-NA}" "${mn:-NA}" "${me:-NA}" "$rmed" "$rmin" "$OMD5" "$EMPT" >> $OUT
    echo "   $VN rc=${rc:-NA} ${ver:-NA} mm=${mm:-NA} med=${med:-NA}/x${rmed:-1} min=${mn:-NA}/x${rmin:-1} out=$OMD5" >> $PROG
    [ "${rc:-1}" != "0" ] && echo "$res" | grep -E 'MSG:|MM ' | head -3 >> $PROG
    if [ "${ver:-PASS}" = "FAIL" ]; then echo "$res" | grep -E '^MM ' | head -20 >> $PROG; fi
  done
}

# K=63 is the brightest documented cell (2.84x claimed)
cell K63 20000 63 2048 2 fp32 0.0015
# c1-like / c7-like sparse n sweep
for n in 256 512 1024 2048 4096 8192 16384; do cell S4 75 32 $n 3 fp32 0.002; done
for n in 256 512 1024 2048 4096 8192 16384; do cell S5 75 32 $n 3 fp16 0.002; done

echo "=== ab378 sparse done $(date +%H:%M:%S) ===" >> $PROG
npu_release >> $PROG
touch $REP/ab378s.done
