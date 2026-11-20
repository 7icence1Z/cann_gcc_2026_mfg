#!/bin/bash
# hzj — 只补 m=75 × BlockDim{1,20,40}，3 轮，reps=300。测完立刻放锁（detable 在排队）。
set +e
if [ -z "$HZ_INSIDE" ]; then
  setsid nohup env HZ_INSIDE=1 bash /workspace/dsh/scripts/hzj_m75.sh \
      > /workspace/dsh/reports/m75.nohup 2>&1 < /dev/null &
  sleep 3; echo "kicked (detached)"; exit 0
fi
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
S=/workspace/dsh/bin; REP=/workspace/dsh/reports
PY=/usr/local/python3.12.16/bin/python3
source $S/npu.sh
: > $REP/m75.log; exec >> $REP/m75.log 2>&1
echo "=== hzj m=75 $(date -u +%H:%M:%S) ==="
M=75; KK=64; DD=3; RP=300
B=$S/bins/P4_m$M; mkdir -p $B; rm -f $B/out_*.bin
$PY $S/oracle4.py $M $KK 1024 $DD 1.0 $B fp32 > $B/o.log 2>&1
R=$(cat $B/r.txt 2>/dev/null); echo "  oracle r=$R"
npu_acquire probe3e < /dev/null
npu_fp
TSV=$REP/m75.tsv; : > $TSV
one() {
  local arm=$1 rd=$2 V=/workspace/dsh/variants/$1
  local I=$V/install/vendors/customize MD=$(cut -d' ' -f1 $V/MD5.txt | head -1)
  local o med mn
  o=$(VAR_NAME=$arm VAR_MD5=$MD ASCEND_CUSTOM_OPP_PATH=$I LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 \
      timeout 900 $S/driver2 $M $KK 1024 $DD $R $RP $B fp32 2>&1)
  med=$(echo "$o"|sed -n 's/.*median=\([0-9.]*\).*/\1/p')
  mn=$(echo "$o"|sed -n 's/.*median=[0-9.]* min=\([0-9.]*\).*/\1/p')
  echo "  m=75 $arm rd=$rd med=$med min=$mn"
  echo -e "$M\t$arm\t$rd\t$med\t$mn" >> $TSV
}
for rd in 1 2 3; do for a in bd1 bd20 bd40; do one $a $rd; done; done
npu_release
echo; echo "=== m=75 汇总（3 轮均值）==="
awk -F'\t' '{s[$2]+=$4; v[$2]+=$5; n[$2]++} END{for(k in s) printf "%-6s med=%.2f min=%.2f\n", k, s[k]/n[k], v[k]/n[k]}' $TSV | sort
echo "=== hzj done $(date -u +%H:%M:%S) ==="
touch $REP/m75.done
