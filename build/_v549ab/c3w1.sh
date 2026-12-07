#!/bin/bash
# c3 W 削减 · 第一轮：**钉形状 + 判臂**
#   fp16 / K>=64 / 单批 / 非 tp1（m*k != 2400），K 与 n 无真值 ⇒ 用判题两读数 109.175(20块) / 71.212(40块) 反查。
#   臂：c3 只可能在 `RadiusGridScan<DD,true>`（稠密臂，n>=256）或 `RadiusVecGateScanHalf`（fp16 门控臂）。
#       q1  = 进 RadiusGridScan 即 return（复用已建好的 pinstall/p1，md5 BB6BD464…）
#       q1b = 进 RadiusVecGateScanHalf 即 return（本脚本新建）
set +e
R=/workspace/dsh/wr/ab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
export RADIUS_REF=$R/gen/radius_ref.py
gen () { python3 -B $R/gen/gen_c3.py $R/fx_$1 $2 $3 $4 $5 1 1 fp16 $6 wrap-attrlocal-global-scan --noref | tail -1; }
gen wA 950  64  16384 2 0.04
gen wB 950  64  8192  2 0.04
gen wC 950  128 16384 2 0.04
gen wD 2000 64  8192  2 0.04
cp $R/vsrc/q1b.cpp $R/proj_qq/op_kernel/radius.cpp
bash $R/build_priv.sh q1b bg | grep -E 'build rc=|install rc=|BUILD DONE|error:' | head -6
echo "  q1b inst=$(cat $R/pinstall/q1b/kernel_md5.txt 2>/dev/null | cut -c1-16)"
rx () {  # $1=pk $2=fx $3=b $4=procs
  local I2=$R/pinstall/$1/vendors/custom
  export LD_LIBRARY_PATH=$I2/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  export ASCEND_CUSTOM_OPP_PATH=$I2
  export RADIUS_RDIM=$3
  for i in $(seq 1 $4); do
    line=$(timeout 300 $R/driver3 $R/fx_$2 10 2>&1 | grep -m1 '^TIMING')
    echo "  $1 $2 b=$3 p$i $line"
  done
}
for fx in wA wB wC wD; do
  echo "=== $fx 全核 Q0 ==="
  rx bd592 $fx 20 3
  rx bd592 $fx 40 3
done
for fx in wA wB; do
  echo "=== $fx 判臂 ==="
  rx p1  $fx 20 3
  rx q1b $fx 20 3
  rx q1b $fx 40 3
done
echo "== C3W1 DONE =="
