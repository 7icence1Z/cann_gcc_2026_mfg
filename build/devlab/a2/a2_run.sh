#!/bin/bash
# A2 -- remote 2d0348f3 point 3: two matched cells, zero-hit arm vs K-1-hit arm.
# Same n/m/K/D/r/blockDim/layout, both arms scan every tile (hits < K => no early exit),
# both write exactly K slots per query. wall(B) - wall(A) prices the hit path alone.
#
#   bash a2_run.sh <variant> [reps]
# Uses the host wall over the reps loop (driver2w): the aclrt event pair is blind on
# this container (constant ~102.7us for every cell including BASE).
set +e
V=${1:?variant}
REPS=${2:-40}
B=/workspace/dsh/bin
D=/workspace/dsh/a2
N=16385; M=520; KK=32; DD=2
R=0.5000
mkdir -p $D/fxA $D/fxB

echo "===== 0. fixtures ====="
for A in A B; do
  if [ ! -f $D/fx$A/ref.bin ]; then
    python3 $D/gen_a2.py $D/fx$A $M $KK $N $DD $A || exit 3
  else
    echo "  reuse fx$A"
  fi
done
cmp -s $D/fxA/x.bin $D/fxB/x.bin && echo "  WARN x.bin identical (should differ in hit placement)"

echo
echo "===== 1. build driver2w (host wall) ====="
if [ ! -x $D/driver2w ]; then
  AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
  LINKLIB=/workspace/dsh/variants/v373-ntab/install/vendors/customize/op_api/lib
  g++ -O2 -std=c++17 $D/driver2w.cpp -o $D/driver2w \
      -I$AH/include -I$LINKLIB/../include \
      -L$LINKLIB -L$AH/lib64 \
      -lcust_opapi -lnnopbase -lascendcl -ldl 2>&1 | head -20
fi
ls -l $D/driver2w || exit 4

echo
echo "===== 2. run both arms (interleaved, $REPS reps each, 3 rounds) ====="
I=/workspace/dsh/variants/$V/install
MD=$(cut -d' ' -f1 /workspace/dsh/variants/$V/MD5.txt 2>/dev/null)
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
source $I/vendors/customize/bin/set_env.bash >/dev/null 2>&1
for round in 1 2 3; do
  for A in A B; do
    echo "--- round=$round arm=$A var=$V"
    VAR_NAME=$V VAR_MD5=$MD \
      LD_LIBRARY_PATH=$I/op_api/lib:/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64:$LD_LIBRARY_PATH \
      timeout 600 $D/driver2w $M $KK $N $DD $R $REPS $D/fx$A fp32 2>&1 | grep -E 'WALLMS|RUN rc|MM i|VARIANT|shape'
  done
done

echo
echo "===== 3. outbin identity check (A and B are DIFFERENT oracles on purpose) ====="
for A in A B; do
  O=$D/out_${V}_$A.bin
  rm -f $O
  VAR_NAME=$V VAR_MD5=$MD OUTBIN=$O \
    LD_LIBRARY_PATH=$I/op_api/lib:/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64:$LD_LIBRARY_PATH \
    timeout 300 $D/driver2w $M $KK $N $DD $R 1 $D/fx$A fp32 2>&1 | grep -E 'RUN rc|MM i'
  echo "  arm=$A out=$(stat -c %s $O 2>/dev/null) B"
done
