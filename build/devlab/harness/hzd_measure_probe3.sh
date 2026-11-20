#!/bin/bash
# hzd — probe3 三问测量（一个 NPU 会话，5 轮交错）
#   Q1 入口开销 vs m（n=1024 D=3 fp32，臂 ret0）
#   Q2 Process 顶 → 段划分后 → GridScan 内 → 造表后（逐段二分）
#   Q3 入口开销 vs 钉死的核数（1/8/20/40，臂 bdN = ret0 内核 + host 钉 SetBlockDim）
# 探针臂不写输出 ⇒ verify 必 FAIL，设计如此。
set +e
if [ -z "$HZ_INSIDE" ]; then
  setsid nohup env HZ_INSIDE=1 bash /workspace/dsh/scripts/hzd_measure_probe3.sh \
      > /workspace/dsh/reports/probe3.nohup 2>&1 < /dev/null &
  sleep 4
  echo "kicked (detached)"
  exit 0
fi
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
S=/workspace/dsh/bin
REP=/workspace/dsh/reports
PY=/usr/local/python3.12.16/bin/python3
source $S/npu.sh
: > $REP/probe3.log
exec >> $REP/probe3.log 2>&1
echo "=== hzd probe3 $(date -u +%H:%M:%S) ==="
npu_acquire probe3 < /dev/null
npu_fp
DT=fp32; DD=3; KK=64
TSV=$REP/probe3.tsv
: > $TSV

oracle() {  # blk m
  local blk=$1 m=$2 B=$S/bin_dummy
  B=$S/bins/P3_${blk}_m${m}
  mkdir -p $B; rm -f $B/out_*.bin
  $PY $S/oracle4.py $m $KK 1024 $DD 1.0 $B $DT > $B/o.log 2>&1
  echo "  oracle $blk m=$m r=$(cat $B/r.txt 2>/dev/null)"
}

run() {  # blk m rd arm
  local blk=$1 m=$2 rd=$3 arm=$4
  local V=/workspace/dsh/variants/$arm B=$S/bins/P3_${blk}_m${m}
  local I=$V/install/vendors/customize MD=$(cut -d' ' -f1 $V/MD5.txt | head -1)
  local o mn rc vf mm R mn2 mx
  R=$(cat $B/r.txt 2>/dev/null)
  o=$(VAR_NAME=$arm VAR_MD5=$MD ASCEND_CUSTOM_OPP_PATH=$I LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 \
      timeout 900 $S/driver2 $m $KK 1024 $DD $R 30 $B $DT 2>&1)
  mn=$(echo "$o"|sed -n 's/.*median=\([0-9.]*\).*/\1/p')
  mn2=$(echo "$o"|sed -n 's/.*median=[0-9.]* min=\([0-9.]*\).*/\1/p')
  mx=$(echo "$o"|sed -n 's/.*max=\([0-9.]*\).*/\1/p')
  rc=$(echo "$o"|sed -n 's/.*RUN rc=\([-0-9]*\).*/\1/p')
  vf=$(echo "$o"|sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
  mm=$(echo "$o"|sed -n 's/.*mismatches=\([0-9-]*\/[0-9]*\).*/\1/p')
  echo "  $blk m=$m rd=$rd $arm med=$mn min=$mn2 max=$mx rc=$rc verify=$vf mm=$mm"
  echo -e "$blk\t$m\t$rd\t$arm\t$mn\t$rc\t$vf\t$mm\t$mn2\t$mx" >> $TSV
  echo "$o" | grep -iE '507035|EZ9999|aivec' | head -2
  npu_fp
}

echo; echo "########## Q1 entry vs m (n=1024 D=3, arm=ret0) ##########"
for m in 1 8 20 33 75 200 600; do oracle Q1 $m; done
for rd in 1 2 3 4 5; do for m in 1 8 20 33 75 200 600; do run Q1 $m $rd ret0; done; done

echo; echo "########## Q2 bisect (n=1024 D=3 m=33) ##########"
oracle Q2 33
for rd in 1 2 3 4 5; do for arm in p0proc p1disp ret0 tabonly; do run Q2 33 $rd $arm; done; done

echo; echo "########## Q3 cores (n=1024 D=3 m=33) ##########"
oracle Q3 33
for rd in 1 2 3 4 5; do for arm in bd1 bd8 bd20 bd40; do run Q3 33 $rd $arm; done; done

npu_release
echo; echo "=== 汇总（5 轮均值）==="
awk -F'\t' '{k=$1" m="$2" "$4; s[k]+=$5; n[k]++; if($6!="0")bad[k]=1}
  END{for(k in s) printf "%-26s %8.3f %s\n", k, s[k]/n[k], (bad[k]?"rc!=0":"")}' $TSV | sort
echo; echo "=== Q2 差分（相对 p0proc）==="
awk -F'\t' '$4=="p0proc"{p+=$5;np++} $4=="p1disp"{a+=$5;na++} $4=="ret0"{r+=$5;nr++} $4=="tabonly"{t+=$5;nt++}
  END{printf "  p0proc=%.3f  p1disp=%.3f (+%.3f)  ret0=%.3f (+%.3f)  tabonly=%.3f (+%.3f)\n",
      p/np,a/na,a/na-p/np,r/nr,r/nr-a/na,t/nt,t/nt-r/nr}' $TSV
echo "=== hzd done $(date -u +%H:%M:%S) ==="
touch $REP/probe3.done
