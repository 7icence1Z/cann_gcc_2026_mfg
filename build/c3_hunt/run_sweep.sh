#!/bin/bash
# run_sweep.sh <install|diag> <grid> [reps]
#   install = pinstall 下的名字（如 v550 / v580a），diag = 共享 diag/install
# ⚠️ 硬坑（PORTAL_STATE §0.1）：**必须同时**切 LD_LIBRARY_PATH 与 ASCEND_CUSTOM_OPP_PATH，
#    否则多条臂会悄悄跑同一个核而不报错。这里每次都打 kernel md5 + 库目录是否存在的自检行。
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
R=/workspace/dsh/wr/ab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
inst=$1; grid=$2; reps=${3:-30}
if [ "$inst" = "diag" ]; then
  I=/workspace/dsh/wr/diag/install/vendors/custom
  MD5=$(md5sum /workspace/dsh/wr/diag/proj/op_kernel/radius.cpp | cut -d' ' -f1)
else
  I=$R/pinstall/$inst/vendors/custom
  MD5=$(cat $R/pinstall/$inst/kernel_md5.txt 2>/dev/null)
fi
echo "=== RUN inst=$inst kernel_md5=$MD5 grid=$grid reps=$reps ==="
echo "I=$I"
test -d $I/op_api/lib && echo "LIBDIR ok" || echo "LIBDIR MISSING"
test -f $R/c3bin/sweep && echo "BIN ok" || echo "BIN MISSING"
env LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH \
    ASCEND_CUSTOM_OPP_PATH=$I:$ASCEND_CUSTOM_OPP_PATH \
    timeout 1200 $R/c3bin/sweep $R/c3shapes/$grid.txt $R/c3data $R/c3shapes/noref_$grid
echo "----- sweep rc=$? -----"
