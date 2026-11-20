#!/bin/bash
# r8 — v380-notab (NRC_GM_PLANE=1, 拆平面免表) vs dt0a (v373 逐字)：真机逐字节 + 同锁背靠背计时。
#   自脱离，产出 /workspace/dsh/reports/det/r8.done 与 r8.tsv。
if [ -z "$HZ_INSIDE" ]; then
  setsid nohup env HZ_INSIDE=1 bash "$0" > /workspace/dsh/reports/det/r8.nohup 2>&1 < /dev/null &
  exit 0
fi
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
S=/workspace/dsh/bin
REP=/workspace/dsh/reports/det
PY=/usr/local/python3.12.16/bin/python3
mkdir -p $REP
source $S/npu.sh
npu_acquire det8 || exit 1
REPS=${REPS:-30}
ROUNDS=${ROUNDS:-5}
OUT=$REP/r8.tsv
printf "grp\tround\tarm\tvariant\tmd5\tD\tm\tK\tn\tdtype\tr\trc\tverify\tmm\tmedian_us\tmin_us\tmean_us\toutmd5\n" > $OUT
npu_fp >> $REP/r8.fp

echo "=== §0 两臂 OUTBIN 是否逐字节相同（若相同 ⇒ 该形状没读表） ===" >> $REP/r8.log
awk -F'\t' 'NR>1{g=$1; rd=$2; arm=$3; m[g"|"rd"|"arm]=$19}
  END{for(k in m){split(k,a,"|"); key=a[1]"|"a[2]; if(a[3]=="A") A[key]=m[k]; else B[key]=m[k]}
      for(k in A) printf "  %s  A=%s B=%s  %s\n", k, A[k], B[k], (A[k]==B[k]?"同":"异")}' $REP/dt0_ab.tsv >> $REP/r8.log 2>/dev/null

cell() {   # G m K n D dtype fill
  local G=$1 M=$2 KK=$3 NN=$4 DD=$5 DT=$6 FL=$7
  local B=$S/bins/R8_$G
  mkdir -p $B
  [ -s $B/ref.bin ] || $PY $S/oracle4.py $M $KK $NN $DD 0.0 $B $DT $FL > $B/oracle.log 2>&1
  local R=$(cat $B/r.txt 2>/dev/null || echo 2.0)
  echo "[$G] m=$M K=$KK n=$NN D=$DD $DT fill=$FL r=$R :: $(tail -1 $B/oracle.log)" | tee -a $REP/r8.log
  local rd arm VN V I MD res rc ver mm med mn me OM
  local sums=""
  for rd in $(seq 1 $ROUNDS); do
    for arm in A B; do
      VN=dt0a; [ "$arm" = "B" ] && VN=v380-notab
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
      printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" \
        "$G" "$rd" "$arm" "$VN" "$MD" "$DD" "$M" "$KK" "$NN" "$DT" "$R" \
        "${rc:-NA}" "${ver:-NA}" "${mm:-NA}" "${med:-NA}" "${mn:-NA}" "${me:-NA}" "$OM" >> $OUT
      echo "  $G rd=$rd $arm rc=${rc:-NA} ${ver:-NA} mm=${mm:-NA} med=${med:-NA} min=${mn:-NA} out=$OM" >> $REP/r8.log
      [ "${rc:-1}" != "0" ] && echo "$res" | grep -E 'MSG:|5070|EZ9999|aivec' | head -2 >> $REP/r8.log
    done
    npu_fp >> $REP/r8.fp
  done
  awk -F'\t' -v g="$G" 'NR>1 && $1==g && $15!="NA" {if($3=="A"){sa+=$15;na++}else{sb+=$15;nb++}}
    END{if(na&&nb) printf "  ==> %s  A=%.3f (n=%d)  B=%.3f (n=%d)  A-B=%.3f us  ratio=%.3f\n", g, sa/na, na, sb/nb, nb, (sa/na)-(sb/nb), (sa/na)/(sb/nb)}' $OUT | tee -a $REP/r8.log
}

cell d3n1024  75 32 1024  3 fp32 0.145
cell d3n16385 75 32 16385 3 fp32 0.145
cell d2n2048  40 32 2048  2 fp32 1.0
cell d2n16385 40 32 16385 2 fp32 1.0

echo "=== OUTBIN md5 table ===" >> $REP/r8.log
awk -F'\t' 'NR>1{g=$1; rd=$2; arm=$3; m[g"|"rd"|"arm]=$18}
  END{for(k in m){split(k,a,"|"); key=a[1]"|"a[2]; if(a[3]=="A") A[key]=m[k]; else B[key]=m[k]}
      for(k in A) printf "  %s  A=%s B=%s  %s\n", k, A[k], B[k], (A[k]==B[k]?"同":"异")}' $OUT >> $REP/r8.log
npu_release
touch $REP/r8.done
echo "=== r8 done $(date +%H:%M:%S) ==="
