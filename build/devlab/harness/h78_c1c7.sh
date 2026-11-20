#!/bin/bash
# h78 — (i) harness floor probe, (ii) PER-PASS price (D=3 vs D=2 at same shape),
#        (iii) validate the cost model against the judge's c1 / c7 readings (m=75 K=32 D=3).
if [ -z "$DETACHED" ]; then
  DETACHED=1 setsid nohup bash "$0" > /workspace/dsh/scripts/h78.log 2>&1 &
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
OUT=$V/logs/c3sweep3.tsv
T0=$(date +%s)
: > $OUT
one() {
  res=$(VAR_NAME=$NAME VAR_MD5=$MD5 \
        LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH \
        timeout 200 $H/sweep3 $2 $3 $4 $1 $5 $6 ${REPS:-25} 2>&1)
  echo "$res" | grep -E '^SWEEP' | tail -1 >> $OUT
  echo "$res" | grep -E '^(SWEEP|FAIL)' | sed 's/^/[t+'"$(($(date +%s)-T0))"'s] /'
}
echo "=== P: harness floor probes (judge c8 reads 14.697us) ==="
one 2 20 16 256 2 fp16
one 2 20 16 2048 2 fp16
one 2 20 16 8192 2 fp16
echo "=== Q: c1 shape fp32 D=3 m=75 K=32 h=4 (judge 39.624us) ==="
for n in 8192 16384 32768 65536; do one 3 75 32 $n 4 fp32; done
echo "=== R: c7 shape fp16 D=3 m=75 K=32 h=4 (judge 34.387us) ==="
for n in 8192 32768 131072; do one 3 75 32 $n 4 fp16; done
echo "=== S: per-pass price  D=3 vs D=2 at m=800 K=64 n=16384 ==="
one 3 800 64 16384 32 fp16
one 2 800 64 16384 32 fp16
one 3 800 64 32768 32 fp16
one 2 800 64 32768 32 fp16
echo "=== T: drift re-reads ==="
one 2 400 64 16384 32 fp16
one 2 800 64 16384 32 fp16
echo "===== tsv ====="
cat $OUT
echo "=== h78 done $(date +%H:%M:%S) total=$(( $(date +%s) - T0 ))s ==="
