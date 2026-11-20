#!/bin/bash
# h76 — c3 cost-structure sweep, part 2: separate (per-pair) from (per-block) from (per-slot).
#   Key trick: r = 0 (h = 0) makes `canScan` false => the whole block loop is skipped
#   (`remain == 0`, radius.cpp L953/L1087/L1091) => that cell measures the WRITE END ALONE.
#   A) n-sweep at m=200   B) n-sweep at m=40      -> slope S(m) = b + e*m  (3rd m => e identified)
#   C) K-sweep at r=0, m=800 -> per-slot price with zero scan
#   D) r=0 at m=200/400      -> per-slot price linear in m?
#   E) r=0 at n=2048/65536   -> does the write end depend on n at all?
if [ -z "$DETACHED" ]; then
  DETACHED=1 setsid nohup bash "$0" > /workspace/dsh/scripts/h76.log 2>&1 &
  echo "KICKED pid=$!"
  exit 0
fi
set +e
V=/workspace/dsh/variants/v373-ntab
NAME=v373-ntab
I=$V/install/vendors/customize
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
H=$V/run
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I:${ASCEND_CUSTOM_OPP_PATH}
MD5=$(cut -d' ' -f1 $V/MD5.txt)
OUT=$V/logs/c3sweep2.tsv
T0=$(date +%s)
: > $OUT
one() {  # D m K n h dtype
  res=$(VAR_NAME=$NAME VAR_MD5=$MD5 \
        LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH \
        timeout 200 $H/sweep3 $2 $3 $4 $1 $5 $6 ${REPS:-25} 2>&1)
  echo "$res" | grep -E '^SWEEP' | tail -1 >> $OUT
  echo "$res" | grep -E '^(SWEEP|FAIL)' | sed 's/^/[t+'"$(($(date +%s)-T0))"'s] /'
}
echo "=== A: n-sweep m=200 K=64 h=32 fp16 ==="
for n in 2048 4096 8192 16384 32768 65536 131072; do one 2 200 64 $n 32 fp16; done
echo "=== B: n-sweep m=40 K=64 h=32 fp16 ==="
for n in 2048 4096 8192 16384 32768 65536 131072; do one 2 40 64 $n 32 fp16; done
echo "=== C: r=0 (write end only) m=800 n=16384 fp16 ==="
for k in 16 32 64 128 256; do one 2 800 $k 16384 0 fp16; done
echo "=== D: r=0 at m=200 / m=400 (K=64 n=16384) ==="
one 2 200 64 16384 0 fp16
one 2 400 64 16384 0 fp16
echo "=== E: r=0 at n=2048 / n=65536 (m=800 K=64) ==="
one 2 800 64 2048 0 fp16
one 2 800 64 65536 0 fp16
echo "=== F: repeat of the c3-sized scan cell (m=800 K=64 n=16384 h=32) for drift ==="
one 2 800 64 16384 32 fp16
echo "===== tsv ====="
cat $OUT
echo "=== h76 done $(date +%H:%M:%S) total=$(( $(date +%s) - T0 ))s ==="
