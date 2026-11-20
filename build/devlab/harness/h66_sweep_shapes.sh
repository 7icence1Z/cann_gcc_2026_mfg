#!/bin/bash
# h66 — P1 shape sweep for the REAL kernel. Runs detached; appends to logs/sweep.tsv.
#   usage: VAR_ROOT=<variant-dir> bash h66_sweep.sh
# Each line: <D> <m> <K> <n> <r> <rc> <verify> <median_us> <min_us>
set +e
V=${VAR_ROOT:-/workspace/dsh/variants/v374-vecidx}
NAME=$(basename "$V")
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=$V/install/vendors/customize
H=$V/run
mkdir -p $H
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I:${ASCEND_CUSTOM_OPP_PATH}
MD5=$(cut -d' ' -f1 $V/MD5.txt)
OUT=$V/logs/sweep.tsv

cat > $H/oracle2.py <<'EOF'
import sys, numpy as np
m, K, n, D, r = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), float(sys.argv[5])
outdir = sys.argv[6]
rs = np.random.RandomState(20261120)
x = (rs.rand(n, D).astype(np.float32) * 10.0).astype(np.float32)
y = (rs.rand(m, D).astype(np.float32) * 10.0).astype(np.float32)
r2 = np.float64(r) * np.float64(r)
border = 0
out = np.full((2, m * K), -1, np.int64)
hit_count = []
for i in range(m):
    d = x.astype(np.float64) - y[i].astype(np.float64)
    d2 = (d * d).sum(1)
    border += int((np.abs(d2 - r2) < 1e-4).sum())
    h = np.nonzero(d2 <= r2)[0][:K]
    hit_count.append(len(h))
    out[0, i * K:i * K + len(h)] = i
    out[1, i * K:i * K + len(h)] = h
x.tofile(outdir + "/x.bin"); y.tofile(outdir + "/y.bin")
np.array([0, n], np.int64).tofile(outdir + "/ptrx.bin")
np.array([0, m], np.int64).tofile(outdir + "/ptry.bin")
out.tofile(outdir + "/ref.bin")
print("ORACLE filled=%d/%d full_queries=%d borderline=%d"
      % (sum(hit_count), m * K, sum(1 for c in hit_count if c == K), border))
EOF
PY=/usr/local/python3.12.16/bin/python3

: > $OUT
echo -e "D\tm\tK\tn\tr\trc\tverify\tmedian_us\tmin_us" >> $OUT

run_one() {
  D=$1; m=$2; K=$3; n=$4; r=$5
  o=$($PY $H/oracle2.py $m $K $n $D $r $H 2>&1 | tail -1)
  res=$(VAR_NAME=$NAME VAR_MD5=$MD5 \
        LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH \
        timeout 180 $H/driver $m $K $n $D $r 20 $H 2>&1)
  rc=$(echo "$res" | sed -n 's/.*RUN rc=\([0-9-]*\).*/\1/p')
  ver=$(echo "$res" | sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
  med=$(echo "$res" | sed -n 's/.*median=\([0-9.]*\).*/\1/p')
  mn=$(echo "$res" | sed -n 's/.*min=\([0-9.]*\).*/\1/p')
  echo -e "$D\t$m\t$K\t$n\t$r\t${rc:-NA}\t${ver:-NA}\t${med:-NA}\t${mn:-NA}" >> $OUT
  echo "[$NAME] D=$D m=$m K=$K n=$n -> rc=${rc:-NA} ${ver:-NA} med=${med:-NA}us min=${mn:-NA}us   ($o)" >> $V/logs/sweep.progress
}

echo "=== sweep start $(date +%H:%M:%S) variant=$NAME md5=$MD5 ===" >> $V/logs/sweep.progress
for n in 256 1024 2048 4096 131072; do
  for D in 3 2; do
    rr=2.5; [ "$D" = "2" ] && rr=2.0
    for mk in "20 120" "40 60" "60 40" "20 16"; do
      set -- $mk
      run_one $D $1 $2 $n $rr
    done
  done
done
echo "=== sweep done $(date +%H:%M:%S) ===" >> $V/logs/sweep.progress
touch $V/logs/sweep.done
