#!/bin/bash
# e2b — 第二轮：① c4-like 的 m 拐点（含重复点测噪声）② r 密度效应 ③ c1 口径标定（m=75,K=32,D=3）
if [ "$1" != "--inner" ]; then
  setsid nohup bash "$0" --inner > /workspace/dsh/reports/e2b.nohup 2>&1 < /dev/null &
  sleep 2; echo "detached $(date +%H:%M:%S)"; exit 0
fi
set +e
V=/workspace/dsh/variants/v735-qcells-ncby-n
I=$V/install/vendors/customize
S=/workspace/dsh/bin
REP=/workspace/dsh/reports
PY=/usr/local/python3.12.16/bin/python3
OUT=$REP/e2b.tsv
PROG=$REP/e2b.progress
rm -f $REP/e2b.done
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I:${ASCEND_CUSTOM_OPP_PATH}
echo "=== e2b start $(date +%H:%M:%S) ===" > $PROG
: > $OUT
printf "tag\tdt\tD\tK\tn\tm\tr\trc\tverify\tmm\tmedian_us\tmin_us\n" >> $OUT

run_one() {
  TAG=$1; dt=$2; D=$3; KK=$4; NN=$5; M=$6; RR=$7
  B=$REP/bins/${TAG}
  rm -rf $B; mkdir -p $B
  o=$($PY $REP/oracle_stream.py $M $KK $NN $D $RR $B $dt 2>&1 | tail -1)
  res=$($S/driver2 $M $KK $NN $D $RR 40 $B $dt 2>&1)
  rc=$(echo "$res" | sed -n 's/.*RUN rc=\([0-9-]*\).*/\1/p')
  ver=$(echo "$res" | sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
  mm=$(echo "$res" | sed -n 's/.*mismatches=\([0-9-]*\).*/\1/p')
  med=$(echo "$res" | sed -n 's/.*median=\([0-9.]*\).*/\1/p')
  mn=$(echo "$res" | sed -n 's/.*min=\([0-9.]*\).*/\1/p')
  printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" \
    "$TAG" "$dt" "$D" "$KK" "$NN" "$M" "$RR" "${rc:-NA}" "${ver:-NA}" "${mm:-NA}" "${med:-NA}" "${mn:-NA}" >> $OUT
  echo "[$TAG] D=$D K=$KK n=$NN m=$M r=$RR rc=${rc:-NA} ${ver:-NA} mm=${mm:-NA} med=${med:-NA} min=${mn:-NA}" >> $PROG
  [ "$o" != "" ] && echo "    $o" >> $PROG
}

# ① c4-like m 拐点 + 重复点（m=6000 再测一次）
run_one k3k   fp32 2 64 20000  3000 2.0
run_one k45k  fp32 2 64 20000  4500 2.0
run_one k6k   fp32 2 64 20000  6000 2.0
run_one k6kb  fp32 2 64 20000  6000 2.0
run_one k8k   fp32 2 64 20000  8000 2.0
run_one k12k  fp32 2 64 20000 12000 2.0
# ② 命中密度（固定 m=6000, n=20000）：r=2.0 全命中 / 0.5 半满 / 0.1 稀疏
run_one r2p0  fp32 2 64 20000  6000 2.0
run_one r0p5  fp32 2 64 20000  6000 0.5
run_one r0p1  fp32 2 64 20000  6000 0.1
# ③ c1 口径标定：m=75 K=32 D=3（§0.3 实测形状），判题 c1 = 9.0 µs，n 未知
run_one c1n1k fp32 3 32  1024    75 2.0
run_one c1n4k fp32 3 32  4096    75 2.0
run_one c1n16k fp32 3 32 16384   75 2.0

echo "=== e2b done $(date +%H:%M:%S) ===" >> $PROG
touch $REP/e2b.done
