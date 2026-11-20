#!/bin/bash
# r5 — §0 前提检验：A = dt0a（= v373 逐字） / B = dt0b（只把两张表的造表循环界置 0）
#   同锁、背靠背交替、ROUNDS 轮 x REPS 次，报 median（µs）。
#   B 臂结果**必然错**（表是全零/垃圾）——本炮只测时间，不比对 OUTBIN。
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
S=/workspace/dsh/bin
REP=/workspace/dsh/reports/det
PY=/usr/local/python3.12.16/bin/python3
mkdir -p $REP
source $S/npu.sh
npu_acquire det0 > $REP/acq.log 2>&1 || exit 1
cat $REP/acq.log
REPS=${REPS:-30}
ROUNDS=${ROUNDS:-6}
OUT=$REP/dt0_ab.tsv
printf "grp\tround\tarm\tvariant\tmd5\tD\tm\tK\tn\tdtype\tfill\tr\trc\tverify\tmm\tmedian_us\tmin_us\tmean_us\toutmd5\n" > $OUT
npu_fp | tee $REP/fp.log

shape() {   # G m K n D dtype fill
  local G=$1 M=$2 KK=$3 NN=$4 DD=$5 DT=$6 FL=$7
  local B=$S/bins/DT0_${G}
  mkdir -p $B
  if [ ! -s $B/ref.bin ]; then
    $PY $S/oracle4.py $M $KK $NN $DD 0.0 $B $DT $FL > $B/oracle.log 2>&1
  fi
  local R=$(cat $B/r.txt 2>/dev/null || echo 2.0)
  echo "[$G] m=$M K=$KK n=$NN D=$DD $DT fill=$FL r=$R :: $(tail -1 $B/oracle.log)"
  local rd arm VN V I MD res rc ver mm med mn me OM
  for rd in $(seq 1 $ROUNDS); do
    for arm in A B; do
      VN=dt0a; [ "$arm" = "B" ] && VN=dt0b
      V=/workspace/dsh/variants/$VN
      I=$V/install/vendors/customize
      MD=$(cut -d' ' -f1 $V/MD5.txt)
      rm -f $B/out_${arm}_${rd}.bin
      res=$(VAR_NAME=$arm VAR_MD5=$MD ASCEND_CUSTOM_OPP_PATH=$I \
            LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 OUTBIN=$B/out_${arm}_${rd}.bin \
            timeout 900 $S/driver2 $M $KK $NN $DD $R $REPS $B $DT 2>&1)
      rc=$(echo "$res" | sed -n 's/.*RUN rc=\([0-9-]*\).*/\1/p')
      ver=$(echo "$res" | sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
      mm=$(echo "$res" | sed -n 's/.*mismatches=\([0-9-]*\).*/\1/p')
      med=$(echo "$res" | sed -n 's/.*median=\([0-9.]*\).*/\1/p')
      mn=$(echo "$res" | sed -n 's/.*min=\([0-9.]*\).*/\1/p')
      me=$(echo "$res" | sed -n 's/.*mean=\([0-9.]*\).*/\1/p')
      OM="-"; [ -s $B/out_${arm}_${rd}.bin ] && OM=$(md5sum $B/out_${arm}_${rd}.bin | cut -c1-8)
      printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" \
        "$G" "$rd" "$arm" "$VN" "$MD" "$DD" "$M" "$KK" "$NN" "$DT" "$FL" "$R" \
        "${rc:-NA}" "${ver:-NA}" "${mm:-NA}" "${med:-NA}" "${mn:-NA}" "${me:-NA}" "$OM" >> $OUT
      echo "  rd=$rd $arm rc=${rc:-NA} ${ver:-NA} mm=${mm:-NA} med=${med:-NA} min=${mn:-NA} mean=${me:-NA} out=$OM"
      [ "${rc:-1}" != "0" ] && echo "$res" | grep -E 'MSG:|5070|EZ9999|aivec' | head -2
    done
  done
  npu_fp >> $REP/fp.log
  # per-shape summary: median of the per-round medians, and per-round delta
  awk -F'\t' -v g="$G" 'NR>1 && $1==g {
      if ($3=="A") {a[NR]=$16; sa+=$16; na++} else {b[NR]=$16; sb+=$16; nb++}
    }
    END{
      if (na>0 && nb>0) printf "  ==> %s  A mean-median=%.3f us (n=%d)   B mean-median=%.3f us (n=%d)   A-B=%.3f us\n",
        g, sa/na, na, sb/nb, nb, (sa/na)-(sb/nb)
    }' $OUT
}

shape n1024  75 32 1024  3 fp32 0.145
shape n2048  75 32 2048  3 fp32 0.145
shape n16385 75 32 16385 3 fp32 0.145

echo
echo "===== full TSV ====="
cat $OUT
echo
echo "===== per-round A/B (shape n1024, the mandated cell) ====="
awk -F'\t' '$1=="n1024" && NR>1 {printf "rd=%s %s med=%s min=%s mean=%s\n",$2,$3,$16,$17,$18}' $OUT
npu_release
touch $REP/dt0.done
echo "=== r5 done $(date +%H:%M:%S) ==="
