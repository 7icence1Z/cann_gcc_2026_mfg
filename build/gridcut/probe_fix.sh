#!/bin/bash
# 用 pinstall/bd592（自带 host）在 fx_full 上跑一遍并逐槽对拍：判"夹具/布局对不对"
R=/workspace/dsh/wr/ab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
ls -d $R/pinstall/* 2>/dev/null | tr '\n' ' '; echo
for arm in bd592 v599-bdms20 h1k g4; do
  if [ -d $R/pinstall/$arm ]; then
    echo "--- $arm kernel_md5=$(cat $R/pinstall/$arm/kernel_md5.txt 2>/dev/null)"
    I3=$R/pinstall/$arm/vendors/custom
    export LD_LIBRARY_PATH=$I3/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
    export ASCEND_CUSTOM_OPP_PATH=$I3
    export OUTBIN=$R/gfx_${arm}_full.bin
    timeout 200 $R/driver3 $R/fx_full 5 2>&1 | grep -m1 TIMING
    python3 -B $R/diffref.py $R/gfx_${arm}_full.bin $R/fx_full/ref.bin 64 2>&1 | head -4
  fi
done