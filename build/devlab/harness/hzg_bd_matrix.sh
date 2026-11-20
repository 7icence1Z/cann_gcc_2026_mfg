#!/bin/bash
# hzg — 加急 Q3 矩阵：m ∈ {1,20,40} × 钉死 BlockDim ∈ {1,20,40}，3 轮交错，reps=300。
# 臂 = bd1/bd20/bd40（内核是 ret0：进 RadiusGridScan 即 return；主机把 SetBlockDim 钉死）。
set +e
if [ -z "$HZ_INSIDE" ]; then
  setsid nohup env HZ_INSIDE=1 bash /workspace/dsh/scripts/hzg_bd_matrix.sh \
      > /workspace/dsh/reports/bdmatrix.nohup 2>&1 < /dev/null &
  sleep 3; echo "kicked (detached)"; exit 0
fi
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
S=/workspace/dsh/bin
REP=/workspace/dsh/reports
PY=/usr/local/python3.12.16/bin/python3
source $S/npu.sh
: > $REP/bdmatrix.log; exec >> $REP/bdmatrix.log 2>&1
echo "=== hzg bd-matrix $(date -u +%H:%M:%S) ==="
npu_acquire probe3c < /dev/null
npu_fp
TSV=$REP/bdmatrix.tsv; : > $TSV
DD=3; KK=64; RP=300
for m in 1 20 40; do
  B=$S/bins/P4_m$m; mkdir -p $B; rm -f $B/out_*.bin
  $PY $S/oracle4.py $m $KK 1024 $DD 1.0 $B fp32 > $B/o.log 2>&1
  echo "  oracle m=$m r=$(cat $B/r.txt 2>/dev/null)"
done
one() {  # arm m rd
  local arm=$1 m=$2 rd=$3 V=/workspace/dsh/variants/$1
  local I=$V/install/vendors/customize MD=$(cut -d' ' -f1 $V/MD5.txt | head -1)
  local B=$S/bins/P4_m$m R=$(cat $S/bins/P4_m$m/r.txt)
  local o
  o=$(VAR_NAME=$arm VAR_MD5=$MD ASCEND_CUSTOM_OPP_PATH=$I LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 \
      timeout 900 $S/driver2 $m $KK 1024 $DD $R $RP $B fp32 2>&1)
  local med=$(echo "$o"|sed -n 's/.*median=\([0-9.]*\).*/\1/p')
  local mn=$(echo "$o"|sed -n 's/.*median=[0-9.]* min=\([0-9.]*\).*/\1/p')
  echo "  m=$m $arm rd=$rd med=$med min=$mn"
  echo -e "$m\t$arm\t$rd\t$med\t$mn" >> $TSV
  npu_fp
}
for rd in 1 2 3; do for m in 1 20 40; do for a in bd1 bd20 bd40; do one $a $m $rd; done; done; done
npu_release
echo; echo "=== 矩阵（median 的均值 / min 的均值，3 轮）==="
awk -F'\t' '{k=$1" "$2; s[k]+=$4; v[k]+=$5; n[k]++} END{for(k in s) printf "%-14s med=%.2f min=%.2f\n", k, s[k]/n[k], v[k]/n[k]}' $TSV | sort -k1,1n
echo "=== hzg done $(date -u +%H:%M:%S) ==="
touch $REP/bdmatrix.done
