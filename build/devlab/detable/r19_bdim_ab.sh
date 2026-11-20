#!/bin/bash
# r19 — 完整内核 bd40(v373=dt0a) vs bd20(bdim20)，c1 形状 + c7 形状，同锁背靠背 5 轮 × 30 reps。
if [ -z "$HZ_INSIDE" ]; then
  setsid nohup env HZ_INSIDE=1 bash "$0" > /workspace/dsh/reports/det/r19.nohup 2>&1 < /dev/null &
  exit 0
fi
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
S=/workspace/dsh/bin
REP=/workspace/dsh/reports/det
PY=/usr/local/python3.12.16/bin/python3
source $S/npu.sh
npu_acquire det19 || exit 1
REPS=30; ROUNDS=5
OUT=$REP/r19.tsv; LOG=$REP/r19.log
printf "grp\tround\tarm\tvariant\tD\tm\tK\tn\tdtype\tr\trc\tverify\tmm\tmedian\tmin\tmean\toutmd5\n" > $OUT
: > $LOG
npu_fp >> $REP/r19.fp

run1() { # B m K n D dt r rounds grp
  local B=$1 M=$2 KK=$3 NN=$4 DD=$5 DT=$6 R=$7 RD=$8 G=$9
  local rd arm V I res rc ver mm med mn me OM VN
  for rd in $(seq 1 $RD); do
    for arm in A B; do
      VN=dt0a; [ "$arm" = "B" ] && VN=bdim20
      V=/workspace/dsh/variants/$VN; I=$V/install/vendors/customize
      [ -d "$I" ] || { echo "MISSING install $VN" >> $LOG; return 1; }
      rm -f $B/out_${arm}_${rd}.bin
      res=$(VAR_NAME=$arm VAR_MD5=x ASCEND_CUSTOM_OPP_PATH=$I \
            LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 OUTBIN=$B/out_${arm}_${rd}.bin \
            timeout 900 $S/driver2 $M $KK $NN $DD $R $REPS $B $DT 2>&1)
      rc=$(echo "$res" | sed -n 's/.*RUN rc=\([0-9-]*\).*/\1/p')
      ver=$(echo "$res" | sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
      mm=$(echo "$res" | sed -n 's/.*mismatches=\([0-9-]*\).*/\1/p')
      med=$(echo "$res" | sed -n 's/.*median=\([0-9.]*\).*/\1/p')
      mn=$(echo "$res" | sed -n 's/.*min=\([0-9.]*\).*/\1/p')
      me=$(echo "$res" | sed -n 's/.*mean=\([0-9.]*\).*/\1/p')
      OM="-"; [ -s $B/out_${arm}_${rd}.bin ] && OM=$(md5sum $B/out_${arm}_${rd}.bin | cut -c1-8)
      printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" \
        "$G" "$rd" "$arm" "$VN" "$DD" "$M" "$KK" "$NN" "$DT" "$R" "${rc:-NA}" "${ver:-NA}" "${mm:-NA}" \
        "${med:-NA}" "${mn:-NA}" "${me:-NA}" "$OM" >> $OUT
      echo "  $G rd=$rd $arm($VN) rc=${rc:-NA} ${ver:-NA} mm=${mm:-NA} med=${med:-NA} min=${mn:-NA} out=$OM" >> $LOG
      [ "${rc:-1}" != "0" ] && echo "$res" | grep -E 'MSG:|5070|EZ9999|aivec' | head -3 | sed 's/^/    !!! /' >> $LOG
    done
    npu_fp >> $REP/r19.fp
  done
}
summ() { awk -F'\t' -v g="$1" 'NR>1 && $1==g && $14!="NA" {if($3=="A"){sa+=$14;na++; xa+=$15;xa_n++}else{sb+=$14;nb++; xb+=$15;xb_n++}}
  END{if(na&&nb) printf "  ==> %-14s median A=%.2f B=%.2f  = %.3f x (A-B=%+.2f)   min A=%.2f B=%.2f = %.3f x\n", g, sa/na, sb/nb, (sa/na)/(sb/nb), (sa/na)-(sb/nb), xa/xa_n, xb/xb_n, (xa/xa_n)/(xb/xb_n)}' $OUT | tee -a $LOG; }

c1() {
  local B=$S/bins/R19_c1; mkdir -p $B
  [ -s $B/ref.bin ] || $PY $S/oracle4.py 75 32 1025 3 0.0 $B fp32 1.0 > $B/oracle.log 2>&1
  local R=$(cat $B/r.txt 2>/dev/null || echo 2.0)
  echo "  [c1 n=1025 D=3 fp32] r=$R :: $(tail -1 $B/oracle.log)" >> $LOG
  run1 $B 75 32 1025 3 fp32 $R $ROUNDS c1_n1025_d3
  summ c1_n1025_d3
}
c7() {
  local B=$S/bins/R19_c7; mkdir -p $B
  [ -s $B/ref.bin ] || $PY $S/oracle4.py 75 32 2048 3 0.0 $B fp16 1.0 > $B/oracle.log 2>&1
  local R=$(cat $B/r.txt 2>/dev/null || echo 2.0)
  echo "  [c7 n=2048 D=3 fp16] r=$R :: $(tail -1 $B/oracle.log)" >> $LOG
  run1 $B 75 32 2048 3 fp16 $R $ROUNDS c7_n2048_d3f16
  summ c7_n2048_d3f16
}

c1
c7

echo "=== OUTBIN 同/异 ===" >> $LOG
awk -F'\t' 'NR>1{g=$1; rd=$2; a=$3; v[g"|"rd"|"a]=$17}
  END{for(k in v){split(k,x,"|"); key=x[1]"|"x[2]; if(x[3]=="A") A[key]=v[k]; else B[key]=v[k]}
      for(k in A) printf "  %-16s A=%s B=%s %s\n", k, A[k], B[k], (A[k]==B[k]?"同":"**异**")}' $OUT >> $LOG
npu_release
touch $REP/r19.done
echo "=== r19 done $(date +%H:%M:%S) ==="
