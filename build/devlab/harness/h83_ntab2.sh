#!/bin/bash
# h83 — 【裁决 ntab】纯造表探针（h81 的参数顺序修好了：one <D> <m> <K> <n> <h> <dtype>）
#   r=0 ⇒ canScan=false ⇒ 块循环整段跳过
#   ⇒ t(r=0) = 启动 + 造表(ntab=min(NB,n)) + 每查询填空槽（与 n 无关）
#   ⇒ 只改 n ⇒ 只有 ntab 变；n>=2048 的几格必须彼此相等（自检）
if [ -z "$DETACHED" ]; then
  DETACHED=1 setsid nohup bash "$0" > /workspace/dsh/scripts/h83.log 2>&1 &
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
OUT=$V/logs/c3sweep5.tsv
T0=$(date +%s)
: > $OUT
one() {   # one D m K n h dtype
  res=$(VAR_NAME=$NAME VAR_MD5=$MD5 \
        LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH \
        timeout 200 $H/sweep3 $2 $3 $4 $1 $5 $6 ${REPS:-25} 2>&1)
  echo "$res" | grep -E '^SWEEP' | tail -1 >> $OUT
  echo "$res" | grep -E '^(SWEEP|FAIL)' | sed 's/^/[t+'"$(($(date +%s)-T0))"'s] /'
}
echo "=== W: r=0 纯造表  m=800 K=64 D=2 fp16  n=256..16384 ==="
for n in 256 512 1024 1536 2048 4096 16384; do one 2 800 64 $n 0 fp16; done
echo "=== W2: m=200 复核 cq 项（与 n 无关的部分）==="
for n in 512 2048 16384; do one 2 200 64 $n 0 fp16; done
echo "=== W3: m=4（每核 1 查询，最薄）==="
one 2 4 64 512 0 fp16
one 2 4 64 2048 0 fp16
echo "=== V: 自检漂移 m=800 K=64 n=16384 h=32（应 ≈135.9）==="
one 2 800 64 16384 32 fp16
echo "===== tsv ====="
cat $OUT
echo "=== h83 done $(date +%H:%M:%S) total=$(( $(date +%s) - T0 ))s ==="
