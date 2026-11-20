#!/bin/bash
# hzi — 测 8 臂（tiling 三刀 + Q2 五刀），m=33 n=1024 D=3 fp32，reps=300，5 轮交错
set +e
if [ -z "$HZ_INSIDE" ]; then
  setsid nohup env HZ_INSIDE=1 bash /workspace/dsh/scripts/hzi_measure8.sh \
      > /workspace/dsh/reports/measure8.nohup 2>&1 < /dev/null &
  sleep 3; echo "kicked (detached)"; exit 0
fi
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
S=/workspace/dsh/bin; REP=/workspace/dsh/reports
source $S/npu.sh
: > $REP/m8.log; exec >> $REP/m8.log 2>&1
echo "=== hzi measure8 $(date -u +%H:%M:%S) ==="
M=33; KK=64; DD=3; RP=300
B=$S/bins/P3_Q2_m33; mkdir -p $B
R=$(cat $B/r.txt 2>/dev/null); [ -z "$R" ] && { echo NO_ORACLE; exit 1; }
echo "  oracle r=$R"
npu_acquire probe3d < /dev/null
npu_fp
TSV=$REP/m8.tsv; : > $TSV
one() {
  local arm=$1 rd=$2 V=/workspace/dsh/variants/$1
  local I=$V/install/vendors/customize MD=$(cut -d' ' -f1 $V/MD5.txt | head -1)
  local o
  o=$(VAR_NAME=$arm VAR_MD5=$MD ASCEND_CUSTOM_OPP_PATH=$I LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 \
      timeout 900 $S/driver2 $M $KK 1024 $DD $R $RP $B fp32 2>&1)
  local med=$(echo "$o"|sed -n 's/.*median=\([0-9.]*\).*/\1/p')
  local mn=$(echo "$o"|sed -n 's/.*median=[0-9.]* min=\([0-9.]*\).*/\1/p')
  echo "  $arm rd=$rd med=$med min=$mn"
  echo -e "$arm\t$rd\t$med\t$mn" >> $TSV
  npu_fp
}
for rd in 1 2 3 4 5; do
  for a in p00entry ptil ptiny ret0 tabonly pgath pgmask pwrite; do one $a $rd; done
done
npu_release
echo; echo "=== 8 臂汇总（5 轮均值）==="
awk -F'\t' '{s[$1]+=$3; v[$1]+=$4; n[$1]++} END{for(k in s) printf "%-10s med=%.2f min=%.2f\n", k, s[k]/n[k], v[k]/n[k]}' $TSV | sort
echo "=== hzi done $(date -u +%H:%M:%S) ==="
touch $REP/measure8.done
