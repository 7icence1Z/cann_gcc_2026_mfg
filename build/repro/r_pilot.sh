#!/bin/bash
# r_pilot.sh 鈥?缂栬瘧骞惰窇 rdrv锛圦1锛氬悓杩涚▼ 8 鏍?脳 ms 涓夋牸 40/20 涓ゆ。锛涗袱绉嶈鏃跺彛寰勶級
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
R=/workspace/dsh/wr/ab
P=$R/pinstall/bd592
I=$P/vendors/custom
D=/workspace/dsh/repro
mkdir -p $D
echo "== kernel md5 (bdenv) =="
cat $P/kernel_md5.txt
echo "== npu =="
npu-smi info 2>/dev/null | head -8
echo "== compile =="
g++ -O2 -std=c++17 -ffp-contract=off $D/rdrv.cpp -o $D/rdrv \
    -I$AH/include -I$I/op_api/include -L$I/op_api/lib -L$AH/lib64 \
    -lcust_opapi -lnnopbase -lascendcl -Wl,-rpath,$I/op_api/lib -Wl,-rpath,$AH/lib64 2>&1 | head -20
echo "bin=$(stat -c %s $D/rdrv 2>/dev/null || echo NONE) B"
[ -x $D/rdrv ] || { echo COMPILE_FAIL; exit 1; }
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64
export ASCEND_CUSTOM_OPP_PATH=$I
echo "== run =="
$D/rdrv $R ${1:-3} 2>&1
echo "== done rc=$? =="
