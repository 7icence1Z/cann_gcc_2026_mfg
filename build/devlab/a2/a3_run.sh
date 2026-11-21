#!/bin/bash
# A3 -- v439-tightscan OUTBIN identity on DENSE-HIT fixtures.
# The four calibration shapes v439 was verified on all have small nh (hits per block),
# so its V_S replacement of the GatherMask-output half was never exercised densely.
# fxA = zero hits, fxB = 31 hits per query splayed over the whole j range (see gen_a2.py).
# Compare slot-by-slot against the known-good v431-pairnb on BOTH arms.
set +e
D=/workspace/dsh/a2
cd $D || exit 2
M=520; KK=32; N=16385; DD=2; R=0.5
for V in v439-tightscan; do
  I=/workspace/dsh/variants/$V/install
  MD=$(cut -d' ' -f1 /workspace/dsh/variants/$V/MD5.txt)
  source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
  source $I/vendors/customize/bin/set_env.bash >/dev/null 2>&1
  for A in A B; do
    O=out_${V}_$A.bin
    rm -f $O
    echo "--- $V arm=$A"
    VAR_NAME=$V VAR_MD5=$MD OUTBIN=$O \
      LD_LIBRARY_PATH=$I/op_api/lib:/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64:$LD_LIBRARY_PATH \
      timeout 300 ./driver2w $M $KK $N $DD $R 1 fx$A fp32 2>&1 | grep -E 'RUN rc|MM i'
  done
done
echo
echo "===== v431-pairnb vs v439-tightscan, slot by slot ====="
for A in A B; do
  X=$D/out_v431-pairnb_$A.bin
  Y=$D/out_v439_$A.bin
  if [ ! -f $X ]; then echo "  MISSING baseline $X"; continue; fi
  if [ ! -f $Y ]; then echo "  MISSING candidate $Y"; continue; fi
  SX=$(stat -c %s $X); SY=$(stat -c %s $Y)
  if cmp -s $X $Y; then
    echo "  IDENTICAL arm=$A  ${SX}B  md5=$(md5sum $X | cut -c1-32)"
  else
    echo "  DIFF      arm=$A  ${SX}B vs ${SY}B  ($(cmp -l $X $Y | wc -l) differing bytes)"
    cmp $X $Y | head -3
  fi
done
