#!/bin/bash
# c2 — cost-structure sweep on the REAL machine, detached.
#   Family F: hits = th (r picked by a margin-maximising grid, so verify stays PASS)
#   Family E: r = 0 exactly (no hits at all) -> isolates the two global scans + K empty writes
#   usage: setsid nohup bash c2_sweep.sh &   ; poll $S/sweep.done
set +e
V=${VAR_ROOT:-/workspace/dsh/variants/v373-ntab}
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=$V/install/vendors/customize
S=/workspace/dsh/c2
MD5=$(cut -d' ' -f1 $V/MD5.txt)
NAME=$(basename $V)
mkdir -p $S/sweep $S/logs && cd $S/sweep
rm -f $S/sweep.done
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
PY=/usr/local/python3.12.16/bin/python3
OUT=$S/sweep.tsv
PROG=$S/logs/sweep.progress

# ---------------- oracle v2: takes an explicit hits target ----------------
cat > $S/oracle_c2.py <<'PYEOF'
import sys, numpy as np
m, K, n, D = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
r_in = float(sys.argv[5]); bx, by = int(sys.argv[6]), int(sys.argv[7])
outdir, dt = sys.argv[8], sys.argv[9]
th = float(sys.argv[10]) if len(sys.argv) > 10 else 1.5 * K
npdt = np.float16 if dt == "fp16" else np.float32
rs = np.random.RandomState(20261120)
L = 10.0
x = (rs.rand(n, D).astype(np.float32) * L).astype(npdt)
y = (rs.rand(m, D).astype(np.float32) * L).astype(npdt)
xf = x.astype(np.float32); yf = y.astype(np.float32)
acc = np.zeros((m, n), np.float32)
for i in range(m):
    d = xf - yf[i]
    a = np.zeros(n, np.float32)
    for q in range(D):
        a = (a + (d[:, q] * d[:, q]).astype(np.float32)).astype(np.float32)
    acc[i] = a

if r_in < 0:
    r = 0.0                      # family E: exactly no hits
elif r_in > 0:
    r = r_in
else:
    r0 = float(np.sqrt(max(th, 0.5) * L * L / (np.pi * max(n, 1))))
    grid = np.arange(max(0.05, r0 * 0.75), r0 * 1.25 + 0.02, max(0.005, r0 * 0.02))
    marg = np.array([np.min(np.abs(acc - np.float32(np.float32(g) ** 2))) for g in grid])
    r = float(grid[int(np.argmax(marg))])
r2 = np.float32(np.float32(r) * np.float32(r))

px = np.array([round(b * n / bx) for b in range(bx + 1)], np.int64)
py = np.array([round(b * m / by) for b in range(by + 1)], np.int64)
px[bx] = n; py[by] = m

out = np.full((2, m * K), -1, np.int64)
filled = 0; fullq = 0; csum = 0
for i in range(m):
    hit = acc[i] <= r2
    gl = np.nonzero(hit)[0]
    b = min(int(np.searchsorted(py, i, side="right")) - 1, by - 1)
    if bx > 1 and b < bx:
        xb, xbe = int(px[b]), int(px[b + 1])
    else:
        xb, xbe = int(px[bx - 1]), int(px[bx])
    c = int(hit[xb:xbe].sum()) if xbe > xb else 0
    csum += c
    h = min(c, K)
    head = gl[:h]
    tail = np.concatenate([np.nonzero(hit[xbe:])[0] + xbe, np.nonzero(hit[:xb])[0]])
    tail = tail[:max(0, K - h)]
    idx = np.concatenate([head, tail])
    out[0, i * K:i * K + len(idx)] = i
    out[1, i * K:i * K + len(idx)] = idx
    filled += len(idx); fullq += int(len(idx) == K)

x.tofile(outdir + "/x.bin"); y.tofile(outdir + "/y.bin")
px.tofile(outdir + "/ptrx.bin"); py.tofile(outdir + "/ptry.bin")
out.tofile(outdir + "/ref.bin")
open(outdir + "/r.txt", "w").write("%.4f\n" % r)
mm = float(np.min(np.abs(acc - r2)))
print("ORACLE r=%.4f margin=%.2e hitslike=%.0f csum=%d filled=%d/%d full=%d/%d"
      % (r, mm, th, csum, filled, m * K, fullq, m))
PYEOF

: > $OUT
echo -e "tag\tD\tm\tK\tn\tbx\tby\tr\trc\tverify\tfill_rate\tcsum\tmedian_us\tmin_us\tmean_us\tnotes" >> $OUT

run_one() { # tag D m K n rq bx by th reps notes
  tag=$1; D=$2; m=$3; K=$4; n=$5; rq=$6; bx=$7; by=$8; th=$9; reps=${10}; notes=${11}
  B=$S/sweep/${tag}
  mkdir -p $B
  o=$($PY $S/oracle_c2.py $m $K $n $D $rq $bx $by $B fp32 $th 2>&1 | tail -1)
  r=$(cat $B/r.txt)
  res=$(VAR_NAME=$NAME VAR_MD5=$MD5 LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 \
        timeout 240 $S/driver3 $m $K $n $D $r $bx $by $reps $B fp32 2>&1)
  rc=$(echo "$res" | sed -n 's/.*RUN rc=\([0-9-]*\).*/\1/p')
  ver=$(echo "$res" | sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
  med=$(echo "$res" | sed -n 's/.*median=\([0-9.]*\).*/\1/p')
  mn=$(echo "$res" | sed -n 's/.*min=\([0-9.]*\).*/\1/p')
  men=$(echo "$res" | sed -n 's/.*mean=\([0-9.]*\).*/\1/p')
  fr=$(echo "$res" | sed -n 's/.*fill_rate=\([0-9.]*\).*/\1/p')
  cs=$(echo "$o" | sed -n 's/.*csum=\([0-9]*\).*/\1/p')
  echo -e "$tag\t$D\t$m\t$K\t$n\t$bx\t$by\t$r\t${rc:-NA}\t${ver:-NA}\t${fr:-NA}\t${cs:-NA}\t${med:-NA}\t${mn:-NA}\t${men:-NA}\t$notes" >> $OUT
  echo "[$tag] n=$n bx=$bx by=$by K=$K m=$m r=$r -> rc=${rc:-NA} ${ver:-NA} med=${med:-NA} min=${mn:-NA} | $o" >> $PROG
  if [ "${ver:-NA}" != "PASS" ]; then echo "$res" | head -6 >> $PROG; fi
}

echo "=== c2 sweep start $(date +%H:%M:%S) variant=$NAME md5=$MD5 ===" >> $PROG
NB='F:3K*bx hits|r0:no hits'

# ---- A: bx sweep at n=2048, K=16 (family F = 3*K*bx hits) ----
run_one bx1  2 20 16 2048 0 1  1  48   15 "single-batch ref"
run_one bx2  2 20 16 2048 0 2  2  96   15 "F"
run_one bx4  2 20 16 2048 0 4  4  192  15 "F"
run_one bx8  2 20 16 2048 0 8  8  384  15 "F"
run_one bx16 2 20 16 2048 0 16 16 768  15 "F"
run_one bx20 2 20 16 2048 0 20 20 960  15 "F"
run_one b1y4 2 20 16 2048 0 1  4  48   15 "c8 shape bx=1,by=4 (F)"
# ---- B: n sweep at bx=4 ----
run_one n256 2 20 16 256  0 4 4 192 15 "F"
run_one n512 2 20 16 512  0 4 4 192 15 "F"
run_one n1k  2 20 16 1024 0 4 4 192 15 "F"
run_one n4k  2 20 16 4096 0 4 4 192 15 "F"
run_one n8k  2 20 16 8192 0 4 4 192 15 "F"
# ---- C: K sweep at n=1024,bx=4 ----
run_one K4   2 20 4  1024 0 4 4 48  15 "F"
run_one K8   2 20 8  1024 0 4 4 96  15 "F"
run_one K32  2 20 32 1024 0 4 4 384 15 "F"
# ---- D: family E, no hits at all (r=0) ----
run_one E_n1k_bx4  2 20 16 1024 -1 4 4 0 15 "E: 0 hits"
run_one E_n2k_bx4  2 20 16 2048 -1 4 4 0 15 "E: 0 hits"
run_one E_n2k_bx8  2 20 16 2048 -1 8 8 0 15 "E: 0 hits"
run_one E_n2k_bx20 2 20 16 2048 -1 20 20 0 15 "E: 0 hits"
# ---- F: tail-active regime (window hits < K) ----
run_one tail_n2k_bx4 2 20 16 2048 0 4 4 32 15 "c<8 per window < K=16"
# ---- G: floor ----
run_one m1_n1k 2 1  16 1024 0 4 4 192 15 "m=1 (floor)"
run_one tiny   2 20 4  256  0 2 2 24  15 "n=256 K=4 bx=2"

echo "=== c2 sweep done $(date +%H:%M:%S) ===" >> $PROG
touch $S/sweep.done
