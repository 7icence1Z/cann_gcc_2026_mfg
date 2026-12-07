#!/bin/bash
# c3 W 削减 · 第三轮：`RadiusRunSegs` 见证（w1 = 区间，w2 = 臂归属），不干真活、不覆盖
set +e
R=/workspace/dsh/wr/ab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
export RADIUS_REF=$R/gen/radius_ref.py
for pk in w1 w2; do
  bash $R/build_priv.sh $pk
  echo "=== BUILD DONE $pk rc=$? ==="
done
for pk in w1 w2; do
  I2=$R/pinstall/$pk/vendors/custom
  export LD_LIBRARY_PATH=$I2/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  export ASCEND_CUSTOM_OPP_PATH=$I2
  export RADIUS_RDIM=20
  for fx in wA wB; do
    export OUTBIN=$R/o_${pk}_${fx}.bin
    $R/driver3 $R/fx_$fx 1 2>&1 | grep -m1 '^TIMING' | sed "s/^/  $pk $fx /"
    python3 $R/dec.py $OUTBIN ${pk}_${fx}
  done
done
echo "== C3W3 DONE =="
