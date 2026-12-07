#!/bin/bash
# ab2.sh — 多批（c2/c8）对拍驱动 driver3：9 参无 diag API，fixture 参数来自 <bindir>/meta.txt
#   compile3                  编译 driver3
#   run3 <pk> <fx> [reps]     跑一簇，OUTBIN=$R/out_<pk>_<fx>.bin，末尾打印 md5
#   md5 <rel>                 md5sum $R/<rel>
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
R=/workspace/dsh/wr/ab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=/workspace/dsh/wr/diag/install/vendors/custom

op=$1
if [ "$op" = "compile3" ]; then
  g++ -O2 -std=c++17 -ffp-contract=off $R/driver3.cpp -o $R/driver3 \
      -I$AH/include -I$I/op_api/include \
      -L$I/op_api/lib -L$AH/lib64 \
      -lcust_opapi -lnnopbase -lascendcl \
      -Wl,-rpath,$I/op_api/lib -Wl,-rpath,$AH/lib64 2>&1 | head -30
  echo "g++ bin=$(stat -c %s $R/driver3 2>/dev/null || echo NONE) B"
  exit 0
fi

if [ "$op" = "md5" ]; then
  md5sum $R/$2
  exit 0
fi

# 把当前 install 快照成 inst/<name>，并记下当时 proj 的内核 md5
# ⇒ 之后可以在**同一台机器、同一次会话**里交替加载 A/B 两套内核，不必重编（真交替配对）
if [ "$op" = "snap" ]; then
  name=$2
  mkdir -p $R/inst
  rm -rf $R/inst/$name
  cp -a $I $R/inst/$name
  md5sum /workspace/dsh/wr/diag/proj/op_kernel/radius.cpp | cut -d' ' -f1 > $R/inst/$name/kernel_md5.txt
  printf '%-10s %s  %s\n' "$name" "$(cat $R/inst/$name/kernel_md5.txt)" "$(du -sh $R/inst/$name | cut -f1)"
  exit 0
fi

if [ "$op" = "snapinfo" ]; then
  for d in $R/inst/*/; do printf '%-10s %s\n' "$(basename $d)" "$(cat $d/kernel_md5.txt 2>/dev/null)"; done
  exit 0
fi

# run4 <pk> <fx> <snap> [reps] —— 用 inst/<snap> 那套内核跑（交替 A/B 用这个）
if [ "$op" = "run4" ]; then
  pk=$2; fx=$3; snap=$4; reps=${5:-20}
  I2=$R/inst/$snap
  MD5=$(cat $I2/kernel_md5.txt 2>/dev/null)
  echo "kernel md5 = $MD5   (snap=$snap)"
  export LD_LIBRARY_PATH=$I2/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  export ASCEND_CUSTOM_OPP_PATH=$I2:$ASCEND_CUSTOM_OPP_PATH
  export VAR_NAME=$pk VAR_MD5=$MD5 OUTBIN=$R/out_${pk}_${fx}.bin
  timeout 600 $R/driver3 $R/fx_${fx} $reps
  echo "----- driver rc=$? -----"
  md5sum $R/out_${pk}_${fx}.bin
  exit 0
fi

if [ "$op" = "run3" ]; then
  pk=$2; fx=$3; reps=${4:-20}
  MD5=$(md5sum /workspace/dsh/wr/diag/proj/op_kernel/radius.cpp | cut -d' ' -f1)
  echo "kernel md5 = $MD5"
  export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  export ASCEND_CUSTOM_OPP_PATH=$I:$ASCEND_CUSTOM_OPP_PATH
  export VAR_NAME=$pk VAR_MD5=$MD5 OUTBIN=$R/out_${pk}_${fx}.bin
  timeout 600 $R/driver3 $R/fx_${fx} $reps
  echo "----- driver rc=$? -----"
  md5sum $R/out_${pk}_${fx}.bin
  exit 0
fi

# run5 <pk> <fx> <priv-name> [reps] —— 用私有安装树 ab/pinstall/<priv-name> 跑（机器共用时用这个）
if [ "$op" = "run5" ]; then
  pk=$2; fx=$3; pn=$4; reps=${5:-20}
  I2=$R/pinstall/$pn/vendors/custom
  MD5=$(cat $R/pinstall/$pn/kernel_md5.txt 2>/dev/null)
  echo "kernel md5 = $MD5   (priv=$pn)"
  export LD_LIBRARY_PATH=$I2/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  export ASCEND_CUSTOM_OPP_PATH=$I2:$ASCEND_CUSTOM_OPP_PATH
  export VAR_NAME=$pk VAR_MD5=$MD5 OUTBIN=$R/out_${pk}_${fx}.bin
  timeout 600 $R/driver3 $R/fx_${fx} $reps
  echo "----- driver rc=$? -----"
  md5sum $R/out_${pk}_${fx}.bin
  exit 0
fi

echo "usage: ab2.sh compile3 | run3 <pk> <fx> [reps] | md5 <rel>"
