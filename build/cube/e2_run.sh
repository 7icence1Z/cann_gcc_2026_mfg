#!/bin/bash
# e2 — 真机 median A/B：安装 + judge-like 形状矩阵，每格 30 reps 取中位数。
# 自分离：HTTP 代理会杀长连接，所以第一段把本体 setsid 出去，调用方立刻返回。
# 输出 /workspace/dsh/reports/e2.tsv，进度 e2.progress。
if [ "$1" != "--inner" ]; then
  mkdir -p /workspace/dsh/reports
  setsid nohup bash "$0" --inner > /workspace/dsh/reports/e2.nohup 2>&1 < /dev/null &
  sleep 2
  echo "detached $(date +%H:%M:%S)"
  exit 0
fi
set +e
V=/workspace/dsh/variants/v735-qcells-ncby-n
I=$V/install/vendors/customize
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
S=/workspace/dsh/bin
REP=/workspace/dsh/reports
PY=/usr/local/python3.12.16/bin/python3
mkdir -p $REP
OUT=$REP/e2.tsv
PROG=$REP/e2.progress
rm -f $REP/e2.done
echo "=== e2 start $(date +%H:%M:%S) ===" > $PROG
echo "  md5: $(cut -d' ' -f1 $V/MD5.txt)" >> $PROG

echo "--- install ---" >> $PROG
bash /workspace/dsh/scripts/h64_install.sh $V >> $PROG 2>&1
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I:${ASCEND_CUSTOM_OPP_PATH}

: > $OUT
printf "tag\tdt\tD\tK\tn\tm\trc\tverify\tmm\tmedian_us\tmin_us\n" >> $OUT

cat > $REP/oracle_stream.py <<'EOF'
import sys
import numpy as np
m, K, n, D, r, outdir, dt = (int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]),
                             int(sys.argv[4]), float(sys.argv[5]), sys.argv[6], sys.argv[7])
rs = np.random.RandomState(20261124)
xf = (rs.rand(n, D).astype(np.float32) * 10.0).astype(np.float32)
yf = (rs.rand(m, D).astype(np.float32) * 10.0).astype(np.float32)
if dt == 'fp16':
    xf.astype(np.float16).tofile(outdir + '/x.bin')
    yf.astype(np.float16).tofile(outdir + '/y.bin')
else:
    xf.tofile(outdir + '/x.bin')
    yf.tofile(outdir + '/y.bin')
out = np.full((2, m * K), -1, np.int64)
r2 = np.float64(r) * np.float64(r)
nhit = 0
for i in range(m):
    d = ((xf - yf[i]) ** 2).sum(1, dtype=np.float64)
    h = np.nonzero(d <= r2)[0][:K]
    if len(h):
        out[0, i * K:i * K + len(h)] = i
        out[1, i * K:i * K + len(h)] = h
        nhit += len(h)
np.array([0, n], np.int64).tofile(outdir + '/ptrx.bin')
np.array([0, m], np.int64).tofile(outdir + '/ptry.bin')
out.tofile(outdir + '/ref.bin')
print("ORACLE m=%d K=%d n=%d D=%d r=%g dt=%s hits=%d/%d" % (m, K, n, D, r, dt, nhit, m * K))
EOF

run_one() {
  TAG=$1; dt=$2; D=$3; KK=$4; NN=$5; M=$6
  B=$REP/bins/${TAG}
  rm -rf $B; mkdir -p $B
  o=$($PY $REP/oracle_stream.py $M $KK $NN $D 2.0 $B $dt 2>&1 | tail -1)
  res=$($S/driver2 $M $KK $NN $D 2.0 30 $B $dt 2>&1)
  rc=$(echo "$res" | sed -n 's/.*RUN rc=\([0-9-]*\).*/\1/p')
  ver=$(echo "$res" | sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
  mm=$(echo "$res" | sed -n 's/.*mismatches=\([0-9-]*\).*/\1/p')
  med=$(echo "$res" | sed -n 's/.*median=\([0-9.]*\).*/\1/p')
  mn=$(echo "$res" | sed -n 's/.*min=\([0-9.]*\).*/\1/p')
  printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" \
    "$TAG" "$dt" "$D" "$KK" "$NN" "$M" "${rc:-NA}" "${ver:-NA}" "${mm:-NA}" "${med:-NA}" "${mn:-NA}" >> $OUT
  echo "[$TAG] dt=$dt D=$D K=$KK n=$NN m=$M rc=${rc:-NA} ${ver:-NA} mm=${mm:-NA} med=${med:-NA} min=${mn:-NA}" >> $PROG
  [ "$o" != "" ] && echo "    $o" >> $PROG
  if [ "${rc:-1}" != "0" ]; then echo "$res" | grep -E 'MSG:' | head -2 >> $PROG; fi
}

# c4-like: fp32 D=2 K=64 n=20000  -> m 扫描直接测出 per-query 单价
run_one c4m2k  fp32 2 64 20000  2000
run_one c4m6k  fp32 2 64 20000  6000
run_one c4m22k fp32 2 64 20000 22000
# c3-like: fp16 D=2 K=64 n=20000
run_one c3m15k fp16 2 64 20000  1500
# c5-like: fp16 D=3 K=64 n=61440
run_one c5m13h fp16 3 64 61440  1275
run_one c5m51h fp16 3 64 61440  5100
# c6-like: fp32 D=2 K=32 n=6000 (m*K>=65536)
run_one c6m2k  fp32 2 32  6000  2048

echo "=== e2 done $(date +%H:%M:%S) ===" >> $PROG
touch $REP/e2.done
