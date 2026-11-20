#!/bin/bash
# r12 — 补齐交付用的 OUTBIN 六档 + fp16 对照（v380-notab vs dt0a=v373 逐字）。
if [ -z "$HZ_INSIDE" ]; then
  setsid nohup env HZ_INSIDE=1 bash "$0" > /workspace/dsh/reports/det/r12.nohup 2>&1 < /dev/null &
  exit 0
fi
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
S=/workspace/dsh/bin
REP=/workspace/dsh/reports/det
PY=/usr/local/python3.12.16/bin/python3
source $S/npu.sh
npu_acquire det12 || exit 1
OUT=$REP/r12.tsv
printf "grp\tround\tarm\tD\tm\tK\tn\tdtype\tr\trc\tverify\tmm\tmedian\tmin\toutmd5\n" > $OUT
npu_fp >> $REP/r12.fp
cell() {  # G m K n D dtype fill rounds
  local G=$1 M=$2 KK=$3 NN=$4 DD=$5 DT=$6 FL=$7 RD=${8:-3}
  local B=$S/bins/R12_$G; mkdir -p $B
  [ -s $B/ref.bin ] || $PY $S/oracle4.py $M $KK $NN $DD 0.0 $B $DT $FL > $B/oracle.log 2>&1
  local R=$(cat $B/r.txt 2>/dev/null || echo 2.0)
  echo "[$G] m=$M K=$KK n=$NN D=$DD $DT fill=$FL r=$R :: $(tail -1 $B/oracle.log)" >> $REP/r12.log
  local rd arm VN V I res rc ver mm med mn OM
  for rd in $(seq 1 $RD); do
    for arm in A B; do
      VN=dt0a; [ "$arm" = "B" ] && VN=v380-notab
      V=/workspace/dsh/variants/$VN; I=$V/install/vendors/customize
      rm -f $B/out_${arm}_${rd}.bin
      res=$(VAR_NAME=$arm VAR_MD5=x ASCEND_CUSTOM_OPP_PATH=$I \
            LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 OUTBIN=$B/out_${arm}_${rd}.bin \
            timeout 900 $S/driver2 $M $KK $NN $DD $R 30 $B $DT 2>&1)
      rc=$(echo "$res" | sed -n 's/.*RUN rc=\([0-9-]*\).*/\1/p')
      ver=$(echo "$res" | sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
      mm=$(echo "$res" | sed -n 's/.*mismatches=\([0-9-]*\).*/\1/p')
      med=$(echo "$res" | sed -n 's/.*median=\([0-9.]*\).*/\1/p')
      mn=$(echo "$res" | sed -n 's/.*min=\([0-9.]*\).*/\1/p')
      OM="-"; [ -s $B/out_${arm}_${rd}.bin ] && OM=$(md5sum $B/out_${arm}_${rd}.bin | cut -c1-8)
      printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" \
        "$G" "$rd" "$arm" "$DD" "$M" "$KK" "$NN" "$DT" "$R" "${rc:-NA}" "${ver:-NA}" "${mm:-NA}" "${med:-NA}" "${mn:-NA}" "$OM" >> $OUT
      echo "  $G rd=$rd $arm rc=${rc:-NA} ${ver:-NA} mm=${mm:-NA} med=${med:-NA} out=$OM" >> $REP/r12.log
      [ "${rc:-1}" != "0" ] && echo "$res" | grep -E 'MSG:|5070|EZ9999|aivec' | head -2 >> $REP/r12.log
    done
  done
  awk -F'\t' -v g="$G" 'NR>1 && $1==g && $13!="NA" {if($3=="A"){sa+=$13;na++}else{sb+=$13;nb++}}
    END{if(na&&nb) printf "  ==> %s A=%.2f B=%.2f A-B=%+.2f us ratio=%.3f\n", g, sa/na, sb/nb, (sa/na)-(sb/nb), (sa/na)/(sb/nb)}' $OUT | tee -a $REP/r12.log
}

cell d2n4097  40 32 4097  2 fp32 1.0    4
cell d3n2048  75 32 2048  3 fp32 0.145  3
cell d2n1025  40 32 1025  2 fp32 1.0    3
cell f16d2n2048 40 32 2048 2 fp16 1.0   2

echo "=== OUTBIN 同/异 ===" >> $REP/r12.log
awk -F'\t' 'NR>1{g=$1; rd=$2; a=$3; v[g"|"rd"|"a]=$15}
  END{for(k in v){split(k,x,"|"); key=x[1]"|"x[2]; if(x[3]=="A") A[key]=v[k]; else B[key]=v[k]}
      for(k in A) printf "  %-14s A=%s B=%s %s\n", k, A[k], B[k], (A[k]==B[k]?"同":"**异**")}' $OUT >> $REP/r12.log
npu_release
touch $REP/r12.done
echo "=== r12 done $(date +%H:%M:%S) ==="
