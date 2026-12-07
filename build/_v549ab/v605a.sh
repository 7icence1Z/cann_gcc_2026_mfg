#!/bin/bash
# v605-c3skip 上机验收：编译 rc=0 → OUTBIN 对拍(vs bd592=v599) → @20 计时 → w1 诊断
set +e
R=/workspace/dsh/wr/ab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
export RADIUS_REF=$R/gen/radius_ref.py

echo "=== [0] w1 诊断（为何无 TIMING/无 OUTBIN）==="
I2=$R/pinstall/w1/vendors/custom
LD_LIBRARY_PATH=$I2/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH ASCEND_CUSTOM_OPP_PATH=$I2 RADIUS_RDIM=20 \
  OUTBIN=$R/o_w1diag.bin timeout 300 $R/driver3 $R/fx_wA 1 > $R/w1diag.log 2>&1
echo "  driver rc=$?"
tail -12 $R/w1diag.log
ls -l $R/o_w1diag.bin 2>&1 | tail -1

echo "=== [1] stage + build v605 ==="
cp $R/vsrc/v605.cpp $R/proj_qq/op_kernel/radius.cpp
md5sum $R/proj_qq/op_kernel/radius.cpp $R/proj_qq/op_host/radius.cpp
bash $R/build_priv.sh v605 bg | grep -E 'kernel md5|build rc=|install rc=|BUILD DONE|error:|RUN='
echo "  v605 inst=$(cut -c1-32 $R/pinstall/v605/kernel_md5.txt 2>/dev/null)"

rx () {  # $1=pk $2=fx $3=procs
  local I3=$R/pinstall/$1/vendors/custom
  export LD_LIBRARY_PATH=$I3/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  export ASCEND_CUSTOM_OPP_PATH=$I3
  export RADIUS_RDIM=20
  for i in $(seq 1 $3); do
    export OUTBIN=$R/out_${1}_${2}_p$i.bin
    line=$(timeout 300 $R/driver3 $R/fx_$2 10 2>&1 | grep -m1 '^TIMING')
    echo "  $1 $2 b=20 p$i $line  md5=$(md5sum $OUTBIN 2>/dev/null | cut -c1-16)"
  done
}
echo "=== [2] OUTBIN 对拍 + 计时：wA ==="
rx bd592 wA 3
rx v605  wA 3
echo "=== [3] OUTBIN 对拍 + 计时：wB ==="
rx bd592 wB 3
rx v605  wB 3
echo "== V605A DONE =="
