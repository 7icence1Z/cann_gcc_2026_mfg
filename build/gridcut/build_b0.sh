#!/bin/bash
set +e
R=/workspace/dsh/wr/ab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
cp $R/vsrc/b0.cpp $R/proj_qq/op_kernel/radius.cpp
bash $R/build_priv.sh b0 > $R/logs_ub/b0_build.log 2>&1
echo "BUILD rc=$? kernel_md5=$(cat $R/pinstall/b0/kernel_md5.txt 2>/dev/null)"
I3=$R/pinstall/b0/vendors/custom
export LD_LIBRARY_PATH=$I3/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
export ASCEND_CUSTOM_OPP_PATH=$I3
for fx in full half; do
  for i in 1 2 3; do
    export OUTBIN=$R/rb0_${fx}_p$i.bin
    echo "  b0 $fx p$i $(timeout 240 $R/driver3 $R/fx_$fx 10 2>&1 | grep -m1 TIMING)"
  done
  echo "  diff b0 $fx: $(python3 -B $R/diffref.py $R/rb0_${fx}_p1.bin $R/fx_$fx/ref.bin 64 2>&1 | head -1)"
done
echo DONE