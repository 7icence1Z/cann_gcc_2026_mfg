#!/bin/bash
# hz3 — v379-c3pack 真机预检 + A/B（同锁背靠背，5 轮 × 30 reps）
#   臂 A = v373-ntab（基点，md5 7cb9b829…），臂 B = v379-c3pack（打包，md5 bfb60909…）
#   每个 shape 两种 r 档：
#     pack  = 显式小 r ⇒ cw ≈ 100 ≤ 128 ⇒ 打包路径真的被走
#     dense = tf=0.5 密度驱动 r ⇒ cw ≫ 128 ⇒ 每对溢出、走回退基链（量"回退的代价"）
#   认证行：VARIANT/MD5/LIB（防跨变体串味）；OUTBIN 逐字节 A vs B。
set +e
if [ -z "$HZ_INSIDE" ]; then
  # 自分离：代理的单次 HTTP 调用撑不住几分钟的链，第二次进来才跑正文。
  setsid nohup env HZ_INSIDE=1 bash /workspace/dsh/scripts/hz3_ab_c3pack.sh \
      > /workspace/dsh/reports/c3pack.nohup 2>&1 < /dev/null &
  sleep 5
  echo "kicked (detached)"
  ps -eo pid,etime,args | grep hz3_ab | grep -v grep | head -2
  exit 0
fi
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
S=/workspace/dsh/bin
REP=/workspace/dsh/reports
PY=/usr/local/python3.12.16/bin/python3
VA=/workspace/dsh/variants/v373-ntab
VB=/workspace/dsh/variants/v379-c3pack
source $S/npu.sh
: > $REP/c3pack_ab.log
exec >> $REP/c3pack_ab.log 2>&1
echo "=== hz3 A/B start $(date -u +%H:%M:%S) ==="
npu_acquire c3pack < /dev/null
npu_fp
M=33; KK=64; DD=2; DT=fp32; ROUNDS=5; REPS=30
: > $REP/c3pack_ab.tsv

md5of() { cut -d' ' -f1 /workspace/dsh/variants/$1/MD5.txt; }
MA=$(md5of v373-ntab); MB=$(md5of v379-c3pack)
echo "MD5 A(v373-ntab)=$MA  B(v379-c3pack)=$MB"

one() {   # $1 tag $2 n $3 mode(pack|dense) $4 r_or_tf
  local tag=$1 n=$2 mode=$3 pv=$4 B R o mn md me mx vf mm lib
  B=$S/bins/C3_$tag; mkdir -p $B
  rm -f $B/ref.bin $B/out_*.bin
  if [ "$mode" = pack ]; then
    $PY $S/oracle4.py $M $KK $n $DD $pv $B $DT > $B/o.log 2>&1
  else
    $PY $S/oracle4.py $M $KK $n $DD 0.0 $B $DT $pv > $B/o.log 2>&1
  fi
  R=$(cat $B/r.txt 2>/dev/null)
  [ -z "$R" ] && { echo "$tag ORACLE FAIL"; head -3 $B/o.log; return 1; }
  echo "--- $tag n=$n mode=$mode pv=$pv -> r=$R $(head -1 $B/o.log)"
  local r
  for r in $(seq 1 $ROUNDS); do
    for arm in A B; do
      if [ $arm = A ]; then V=$VA; else V=$VB; fi
      local I=$V/install/vendors/customize MD=$(md5of $(basename $V))
      o=$(VAR_NAME=$arm VAR_MD5=$MD ASCEND_CUSTOM_OPP_PATH=$I LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 \
          OUTBIN=$B/out_${arm}_$r.bin timeout 900 $S/driver2 $M $KK $n $DD $R $REPS $B $DT 2>&1)
      mn=$(echo "$o"|sed -n 's/.*median=\([0-9.]*\).*/\1/p')
      mi=$(echo "$o"|sed -n 's/.* min=\([0-9.]*\).*/\1/p')
      me=$(echo "$o"|sed -n 's/.*mean=\([0-9.]*\).*/\1/p')
      mx=$(echo "$o"|sed -n 's/.*max=\([0-9.]*\).*/\1/p')
      vf=$(echo "$o"|sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
      mm=$(echo "$o"|sed -n 's/.*mismatches=\([0-9-]*\/[0-9]*\).*/\1/p')
      lib=$(echo "$o"|sed -n 's/.*LIB aclnnRadius from \(.*\)/\1/p')
      rc=$(echo "$o"|sed -n 's/.*RUN rc=\([-0-9]*\).*/\1/p')
      echo "  r=$r $arm med=$mn min=$mi mean=$me max=$mx rc=$rc verify=$vf mm=$mm"
      echo -e "$tag\t$n\t$r\t$arm\t$mn\t$mi\t$me\t$mx\t$rc\t$vf\t$mm\t$lib" >> $REP/c3pack_ab.tsv
      echo "$o" | grep -iE '507035|507053|507057|EZ9999|aivec|error|ERROR' | head -3
      npu_fp
    done
  done
  echo "--- OUTBIN md5 ($tag):"
  md5sum $B/out_A_*.bin 2>/dev/null | awk '{print "   A",$1}' | sort | uniq -c
  md5sum $B/out_B_*.bin 2>/dev/null | awk '{print "   B",$1}' | sort | uniq -c
}

one  n2048_pack   2048  pack  0.244
one  n2048_dense  2048  dense 0.5
one  n4097_pack   4097  pack  0.122
one  n4097_dense  4097  dense 0.5
one  n16385_pack  16385 pack  0.031
one  n16385_dense 16385 dense 0.5
one  n1025_pack   1025  pack  0.488
one  n1025_dense  1025  dense 0.5
one  n1536_pack   1536  pack  0.326
one  n1536_dense  1536  dense 0.5

npu_release
echo
echo "=== 汇总（每档 A/B 的 median-of-medians） ==="
awk -F'\t' '{k=$1; a[k]=1; if($4=="A"){ta[k]+=$5; na[k]++} else {tb[k]+=$5; nb[k]++}} END{
  printf "%-14s %10s %10s %8s\n","tag","A(median)","B(median)","B/A";
  for(k in a) printf "%-14s %10.3f %10.3f %8.4f\n",k,ta[k]/na[k],tb[k]/nb[k],(tb[k]/nb[k])/(ta[k]/na[k]);
}' $REP/c3pack_ab.tsv | sort
echo
echo "=== verify / rc 全表检查 ==="
awk -F'\t' '$10!="PASS" || $9!="0" {print "BAD:",$1,$4,"rc="$9,"verify="$10,"mm="$11}' $REP/c3pack_ab.tsv | head -20
echo "(上面为空 = 100 次运行全部 rc=0 且 verify=PASS)"
echo "=== hz3 done $(date -u +%H:%M:%S) ==="
touch $REP/c3pack_ab.done
