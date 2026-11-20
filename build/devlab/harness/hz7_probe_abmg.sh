#!/bin/bash
# hz7 — 一个 NPU 会话干两件事：
#  A) 造表探针扫 n（base vs ret0 vs tabonly）⇒ 把"每核固定标量活"钉出数来
#     ret0     = 进 RadiusGridScan 即返回（启动 + tiling + 路由）
#     tabonly  = 两张表造完即返回
#     new-new  = tabonly - ret0 = 造表（2 x min(NB,n) 次标量 SetValue）
#     ⚠️ 探针臂不写输出 ⇒ verify 必 FAIL，这是设计（不是速度数据点）
#  B) 大 m 的聚焦 A/B（m=33 时每核只有 ~1 条查询，打包铺不开 ⇒ 看不出链条的赢面）
set +e
if [ -z "$HZ_INSIDE" ]; then
  setsid nohup env HZ_INSIDE=1 bash /workspace/dsh/scripts/hz7_probe_abmg.sh \
      > /workspace/dsh/reports/probe2.nohup 2>&1 < /dev/null &
  sleep 4
  echo "kicked (detached)"
  exit 0
fi
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
S=/workspace/dsh/bin
REP=/workspace/dsh/reports
PY=/usr/local/python3.12.16/bin/python3
source $S/npu.sh
: > $REP/probe2.log
exec >> $REP/probe2.log 2>&1
echo "=== hz7 start $(date -u +%H:%M:%S) ==="
npu_acquire c3probe < /dev/null
npu_fp
DT=fp32; DD=2; KK=64
md5of() { cut -d' ' -f1 /workspace/dsh/variants/$1/MD5.txt; }
V(){ case $1 in base) echo /workspace/dsh/variants/v373-ntab;; ret0) echo /workspace/dsh/variants/ret0;; tabonly) echo /workspace/dsh/variants/tabonly;; esac; }

# ---------------- A) 造表探针 ----------------
echo; echo "########## A. table-build probe (m=33 r=1.0) ##########"
: > $REP/probe2_tab.tsv
for nn in 320 900 1025 2048 4097; do
  B=$S/bins/TB_$nn; mkdir -p $B; rm -f $B/out_*.bin
  $PY $S/oracle4.py 33 $KK $nn $DD 1.0 $B $DT > $B/o.log 2>&1
  R=$(cat $B/r.txt)
  echo "--- n=$nn r=$R $(head -1 $B/o.log)"
  for rd in 1 2 3; do
    for arm in base ret0 tabonly; do
      VV=$(V $arm); I=$VV/install/vendors/customize; MD=$(md5of $(basename $VV))
      o=$(VAR_NAME=$arm VAR_MD5=$MD ASCEND_CUSTOM_OPP_PATH=$I LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 \
          OUTBIN=$B/out_${arm}_$rd.bin timeout 900 $S/driver2 33 $KK $nn $DD $R 30 $B $DT 2>&1)
      mn=$(echo "$o"|sed -n 's/.*median=\([0-9.]*\).*/\1/p')
      vf=$(echo "$o"|sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
      mm=$(echo "$o"|sed -n 's/.*mismatches=\([0-9-]*\/[0-9]*\).*/\1/p')
      rc=$(echo "$o"|sed -n 's/.*RUN rc=\([-0-9]*\).*/\1/p')
      echo "  rd=$rd $arm med=$mn rc=$rc verify=$vf mm=$mm"
      echo -e "$nn\t$rd\t$arm\t$mn\t$rc\t$vf\t$mm" >> $REP/probe2_tab.tsv
      echo "$o" | grep -iE '507035|EZ9999|aivec' | head -2
    done
  done
done

# ---------------- B) 大 m 聚焦 A/B ----------------
echo; echo "########## B. focused A/B m=800 ##########"
: > $REP/probe2_abg.tsv
M=800
one() {  # tag n mode pv
  local tag=$1 n=$2 mode=$3 pv=$4 B R o mn vf mm rc lib arm VV I MD
  B=$S/bins/MG_$tag; mkdir -p $B; rm -f $B/out_*.bin
  if [ "$mode" = pack ]; then $PY $S/oracle4.py $M $KK $n $DD $pv $B $DT > $B/o.log 2>&1
  else $PY $S/oracle4.py $M $KK $n $DD 0.0 $B $DT $pv > $B/o.log 2>&1; fi
  R=$(cat $B/r.txt 2>/dev/null); [ -z "$R" ] && { echo "$tag ORACLE FAIL"; return 1; }
  echo "--- $tag n=$n mode=$mode -> r=$R $(head -1 $B/o.log)"
  for rd in 1 2 3 4 5; do
    for arm in A B; do
      if [ $arm = A ]; then VV=/workspace/dsh/variants/v373-ntab; else VV=/workspace/dsh/variants/v379-c3pack; fi
      I=$VV/install/vendors/customize; MD=$(md5of $(basename $VV))
      o=$(VAR_NAME=$arm VAR_MD5=$MD ASCEND_CUSTOM_OPP_PATH=$I LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 \
          OUTBIN=$B/out_${arm}_$rd.bin timeout 900 $S/driver2 $M $KK $n $DD $R 30 $B $DT 2>&1)
      mn=$(echo "$o"|sed -n 's/.*median=\([0-9.]*\).*/\1/p')
      vf=$(echo "$o"|sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
      mm=$(echo "$o"|sed -n 's/.*mismatches=\([0-9-]*\/[0-9]*\).*/\1/p')
      rc=$(echo "$o"|sed -n 's/.*RUN rc=\([-0-9]*\).*/\1/p')
      lib=$(echo "$o"|sed -n 's/.*LIB aclnnRadius from \(.*\)/\1/p')
      echo "  rd=$rd $arm med=$mn rc=$rc verify=$vf mm=$mm"
      echo -e "$tag\t$n\t$rd\t$arm\t$mn\t$rc\t$vf\t$mm\t$lib" >> $REP/probe2_abg.tsv
      echo "$o" | grep -iE '507035|EZ9999|aivec' | head -2
      npu_fp
    done
  done
  echo "--- md5 ($tag):"; md5sum $B/out_A_*.bin $B/out_B_*.bin | awk '{print "   ",$1}' | sort | uniq -c
}
one m800_n2048_pack   2048  pack  0.244
one m800_n4097_pack   4097  pack  0.122
one m800_n16385_pack  16385 pack  0.031
one m800_n16385_dense 16385 dense 0.5

npu_release
echo; echo "=== A 汇总 (median of 3 rounds) ==="
awk -F'\t' '{k=$1"|"$3; s[k]+=$4; n[k]++} END{for(k in s) printf "%-16s %s %8.3f\n",k,"",s[k]/n[k]}' $REP/probe2_tab.tsv | sort
echo "=== B 汇总 ==="
awk -F'\t' '{k=$1; if($4=="A"){ta[k]+=$5;na[k]++}else{tb[k]+=$5;nb[k]++}} END{
  printf "%-20s %10s %10s %8s\n","tag","A","B","B/A";
  for(k in ta) printf "%-20s %10.3f %10.3f %8.4f\n",k,ta[k]/na[k],tb[k]/nb[k],(tb[k]/nb[k])/(ta[k]/na[k]);}' $REP/probe2_abg.tsv | sort
echo "=== rc/verify 异常 ==="
awk -F'\t' '($5!="0"||$6!="PASS"){print "B-BAD:",$1,$4,$5,$6,$7}' $REP/probe2_abg.tsv | head
echo "=== hz7 done $(date -u +%H:%M:%S) ==="
touch $REP/probe2.done
