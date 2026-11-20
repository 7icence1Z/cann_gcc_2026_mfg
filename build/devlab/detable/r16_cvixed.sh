#!/bin/bash
# r16 — v380-cvixed 验证：① 6 档 OUTBIN 逐字节 vs v373(dt0a)  ② 3 形状同锁背靠背 A/B 计时。
#   A = dt0a (v373-ntab 逐字)   B = v380-cvixed
if [ -z "$HZ_INSIDE" ]; then
  setsid nohup env HZ_INSIDE=1 bash "$0" > /workspace/dsh/reports/det/r16.nohup 2>&1 < /dev/null &
  exit 0
fi
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
S=/workspace/dsh/bin
REP=/workspace/dsh/reports/det
PY=/usr/local/python3.12.16/bin/python3
source $S/npu.sh
npu_acquire det16 || exit 1
REPS=30; ROUNDS=5
OUT=$REP/r16.tsv
printf "grp\tround\tarm\tD\tm\tK\tn\tdtype\tr\trc\tverify\tmm\tmedian\tmin\tmean\toutmd5\n" > $OUT
npu_fp >> $REP/r16.fp
LOG=$REP/r16.log
: > $LOG

run1() { # B(inds) m K n D dt r reps rounds grp
  local B=$1 M=$2 KK=$3 NN=$4 DD=$5 DT=$6 R=$7 RD=$8 G=$9
  local rd arm V I res rc ver mm med mn me OM
  for rd in $(seq 1 $RD); do
    for arm in A B; do
      VN=dt0a; [ "$arm" = "B" ] && VN=v380-cvixed
      V=/workspace/dsh/variants/$VN; I=$V/install/vendors/customize
      [ -d "$I" ] || { echo "MISSING install for $VN" >> $LOG; return 1; }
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
      printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" \
        "$G" "$rd" "$arm" "$DD" "$M" "$KK" "$NN" "$DT" "$R" "${rc:-NA}" "${ver:-NA}" "${mm:-NA}" "${med:-NA}" "${mn:-NA}" "${me:-NA}" "$OM" >> $OUT
      echo "  $G rd=$rd $arm rc=${rc:-NA} ${ver:-NA} mm=${mm:-NA} med=${med:-NA} out=$OM" >> $LOG
      if [ "${rc:-1}" != "0" ]; then
        echo "  !!! $G $arm FAILED — 错误原文：" >> $LOG
        echo "$res" | grep -E 'MSG:|5070|EZ9999|aivec|error' | head -5 | sed 's/^/    /' >> $LOG
        echo "$res" | head -5 | sed 's/^/    RAW: /' >> $LOG
      fi
    done
  done
  return 0
}

summ() { awk -F'\t' -v g="$1" 'NR>1 && $1==g && $13!="NA" {if($3=="A"){sa+=$13;na++}else{sb+=$13;nb++}}
  END{if(na&&nb) printf "  ==> %-12s A=%.2f B=%.2f  A-B=%+.2f us  ratio=%.3f  (n=%d/%d)\n", g, sa/na, sb/nb, (sa/na)-(sb/nb), (sa/na)/(sb/nb), na, nb}' $OUT | tee -a $LOG; }

echo "########## ① OUTBIN 逐字节（复用已有 bins，不重造 oracle）##########" >> $LOG
mkdir -p $S/bins/R16
for spec in "R12_d2n2048o:R8_d2n2048" "R16_d2n4097:R12_d2n4097" "R16_d2n16385:R8_d2n16385" \
            "R16_d3n2048:R12_d3n2048" "R16_n1025:R12_d2n1025" "R16_f16d2n2048:R12_f16d2n2048"; do
  echo "  (skip reshuffle) $spec" >> $LOG
done
# 直接复用原 bins 目录，逐格两轮
ob() { # srcbins m K n D dt grp   (r 一律从该 bins 的 r.txt 读)
  local B=$S/bins/$1 M=$2 KK=$3 NN=$4 DD=$5 DT=$6 G=$7
  local R=$(cat $B/r.txt 2>/dev/null || echo 2.0)
  echo "  [$G] r=$R :: $(tail -1 $B/oracle.log 2>/dev/null)" >> $LOG
  run1 $B $M $KK $NN $DD $DT $R 2 $G
}
ob R8_d2n2048     40 32 2048  2 fp32 o_d2n2048
ob R12_d2n4097    40 32 4097  2 fp32 o_d2n4097
ob R8_d2n16385    40 32 16385 2 fp32 o_d2n16385
ob R12_d3n2048    75 32 2048  3 fp32 o_d3n2048
ob R12_d2n1025    40 32 1025  2 fp32 o_n1025
ob R12_f16d2n2048 40 32 2048  2 fp16 o_f16

echo "=== OUTBIN 同/异 ===" >> $LOG
awk -F'\t' 'NR>1 && $1 ~ /^o_/ {g=$1; rd=$2; a=$3; v[g"|"rd"|"a]=$16}
  END{for(k in v){split(k,x,"|"); key=x[1]"|"x[2]; if(x[3]=="A") A[key]=v[k]; else B[key]=v[k]}
      for(k in A) printf "  %-14s A=%s B=%s %s\n", k, A[k], B[k], (A[k]==B[k]?"同":"**异**")}' $OUT >> $LOG

echo "########## ② 计时 A/B（5 轮 × 30 reps，同锁交错）##########" >> $LOG
# c1 形状：m=75 K=32 n=1025 D=3 fp32，r=0.012（lead 指定），先造 oracle 看 fill
B1=$S/bins/R16_c1n1025
mkdir -p $B1
[ -s $B1/ref.bin ] || $PY $S/oracle4.py 75 32 1025 3 0.0 $B1 fp32 1.0 > $B1/oracle.log 2>&1
R1=$(cat $B1/r.txt 2>/dev/null || echo 0.012)
echo "  [c1] $(tail -1 $B1/oracle.log)  r=$R1" >> $LOG

run1 $B1        75 32 1025  3 fp32 $R1 $ROUNDS t_c1_n1025
summ t_c1_n1025
run1 $S/bins/R12_d3n2048  75 32 2048 3 fp32 0.0 $ROUNDS t_d3n2048
summ t_d3n2048
run1 $S/bins/R8_d2n16385  40 32 16385 2 fp32 11.9 $ROUNDS t_d2n16385
summ t_d2n16385

echo "=== 全表 ===" >> $LOG
awk -F'\t' 'NR>1{printf "%-14s rd=%s %s med=%7s rc=%s %s mm=%s out=%s\n",$1,$2,$3,$13,$10,$11,$12,$16}' $OUT >> $LOG
npu_fp >> $REP/r16.fp
npu_release
touch $REP/r16.done
echo "=== r16 done $(date +%H:%M:%S) ==="
