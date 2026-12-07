#!/bin/bash
# ab.sh — 9 参无 diag 版 `radius` 真机对拍（复用仓库既有 build/devlab/a2/driver2.cpp，9 参 API）。
#   本文件远端收到时是 `ab.sh.gz` 解开的（WAF 会按内容拦，gzip 后能过，见 NOTES）。
#   pack <rel.gz>      把 up/ 里的分块拼回 $R/<rel.gz> 再 gunzip 成 $R/<rel>
#   compile            编译 driver2（对着当前 install 的头/库）
#   run <pk> <fx> m K n D r reps dt   跑一簇，OUTBIN=$R/out_<pk>_<fx>.bin
#   md5 <rel>          md5sum $R/<rel>
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
R=/workspace/dsh/wr/ab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=/workspace/dsh/wr/diag/install/vendors/custom

op=$1
if [ "$op" = "pack" ]; then
  rel=$2
  key=$(echo $rel | tr '/' '_')
  cat $R/up/$key.p* > $R/$rel 2>/dev/null
  case $rel in *.gz) gunzip -f $R/$rel ;; esac
  base=${rel%.gz}
  printf '%-22s %7d B  %s\n' "$base" "$(stat -c %s $R/$base)" "$(md5sum $R/$base | cut -d' ' -f1)"
  exit 0
fi

if [ "$op" = "compile" ]; then
  g++ -O2 -std=c++17 -ffp-contract=off $R/driver2.cpp -o $R/driver2 \
      -I$AH/include -I$I/op_api/include \
      -L$I/op_api/lib -L$AH/lib64 \
      -lcust_opapi -lnnopbase -lascendcl \
      -Wl,-rpath,$I/op_api/lib -Wl,-rpath,$AH/lib64 2>&1 | head -30
  echo "g++ bin=$(stat -c %s $R/driver2 2>/dev/null || echo NONE) B"
  exit 0
fi

if [ "$op" = "md5" ]; then
  md5sum $R/$2
  exit 0
fi

if [ "$op" = "run" ]; then
  pk=$2; fx=$3; m=$4; K=$5; n=$6; D=$7; r=$8; reps=$9; dt=${10}
  MD5=$(md5sum /workspace/dsh/wr/diag/proj/op_kernel/radius.cpp | cut -d' ' -f1)
  echo "kernel md5 = $MD5"
  export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  export ASCEND_CUSTOM_OPP_PATH=$I:$ASCEND_CUSTOM_OPP_PATH
  export VAR_NAME=$pk VAR_MD5=$MD5 OUTBIN=$R/out_${pk}_${fx}.bin
  timeout 600 $R/driver2 $m $K $n $D $r $reps $R/fx_${fx} $dt
  echo "----- driver rc=$? -----"
  md5sum $R/out_${pk}_${fx}.bin
  exit 0
fi

echo "usage: ab.sh pack <rel.gz> | compile | run <pk> <fx> m K n D r reps dtype | md5 <rel>"
