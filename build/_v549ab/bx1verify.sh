#!/bin/bash
# v603-bxheadsafe 三步验收（**只建不发**，全部 devlab 本地）
#   ① 编译证据：源码 md5 / install kernel_md5 / .o 体积
#   ② wrap 格翻转：v574 应 FAIL、v603 应 PASS（bhead 的两趟列表 B++C++B++A 在 bx>1 时打乱）
#   ③ 零漂移对照：4 个 bx==1 格必须与 v574 **逐字节相同**
set +e
R=/workspace/dsh/wr/ab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
export RADIUS_REF=$R/gen/radius_ref.py
cp $R/vsrc/bx1_kernel.cpp $R/proj_qq/op_kernel/radius.cpp
cp $R/vsrc/bx1_host.cpp   $R/proj_qq/op_host/radius.cpp
bash $R/build_priv.sh bx1 bg | grep -E 'build rc=|install rc=|BUILD DONE|error:' | head -8
echo "src_kern=$(md5sum $R/proj_qq/op_kernel/radius.cpp | cut -c1-32)"
echo "src_host=$(md5sum $R/proj_qq/op_host/radius.cpp | cut -c1-32)"
echo "inst_md5=$(cat $R/pinstall/bx1/kernel_md5.txt 2>/dev/null)"
find $R/pinstall/bx1 -name 'radius*.o' -printf '%f %s B\n' 2>/dev/null | head -6
run () {  # $1=pk $2=fx
  local I2=$R/pinstall/$1/vendors/custom
  LD_LIBRARY_PATH=$I2/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH ASCEND_CUSTOM_OPP_PATH=$I2 \
    OUTBIN=$R/_o_$1_$2.bin timeout 300 $R/driver3 $R/fx_$2 1 > /dev/null 2>&1
}
echo "=== wrap 翻转 8 格 + 零漂移 4 格 ==="
for fx in c3mb4f16sp c3mb4f32sp c3mb2f32sp c3mb4f16md c3mb4f16n4k c3mb10f16sp c3k4_07 c3k2_04 \
          c3d03 c3mb4fp16 c3D3_12 c3K128; do
  run v574 $fx
  run bx1  $fx
  a=$(md5sum $R/_o_v574_$fx.bin 2>/dev/null | cut -c1-12)
  b=$(md5sum $R/_o_bx1_$fx.bin  2>/dev/null | cut -c1-12)
  r=$(md5sum $R/fx_$fx/ref.bin  2>/dev/null | cut -c1-12)
  pa=FAIL; pb=FAIL
  [ "$a" = "$r" ] && pa=PASS
  [ "$b" = "$r" ] && pb=PASS
  pair=SAME; [ "$a" = "$b" ] || pair=DIFF
  printf '%-14s v574=%s bx1=%s ref=%s | v574_vs_ref=%s bx1_vs_ref=%s | pair=%s\n' "$fx" "$a" "$b" "$r" "$pa" "$pb" "$pair"
done
echo "== BX1 VERIFY DONE =="
