#!/bin/bash
# run4.sh — entry-split：编译/运行 driver4（四口径计时 + 多 fixture 交错）
#   compile4
#   runb <pk> <dir1[,dir2,..]> [reps] [rounds] [nh]
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
R=/workspace/dsh/wr/es
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=/workspace/dsh/wr/diag/install/vendors/custom

op=$1
if [ "$op" = "compile4" ]; then
  g++ -O2 -std=c++17 -ffp-contract=off $R/driver4.cpp -o $R/driver4 \
      -I$AH/include -I$I/op_api/include \
      -L$I/op_api/lib -L$AH/lib64 \
      -lcust_opapi -lnnopbase -lascendcl -ldl \
      -Wl,-rpath,$I/op_api/lib -Wl,-rpath,$AH/lib64 2>&1 | head -30
  echo "g++ bin=$(stat -c %s $R/driver4 2>/dev/null || echo NONE) B"
  exit 0
fi

if [ "$op" = "runb" ]; then
  pk=$2; NAMES=$3; reps=${4:-30}; rounds=${5:-2}; nh=${6:-60}
  MD5=$(md5sum /workspace/dsh/wr/diag/proj/op_kernel/radius.cpp | cut -d' ' -f1)
  echo "kernel md5 = $MD5"
  DIRS=""
  IFS=',' read -ra ARR <<< "$NAMES"
  for a in "${ARR[@]}"; do DIRS="$DIRS,$R/fx/$a"; done
  DIRS=${DIRS#,}
  export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  export ASCEND_CUSTOM_OPP_PATH=$I:$ASCEND_CUSTOM_OPP_PATH
  export VAR_NAME=$pk VAR_MD5=$MD5
  echo "fixtures: $NAMES"
  timeout 900 $R/driver4 "$DIRS" $reps $rounds $nh
  echo "----- driver rc=$? -----"
  exit 0
fi

echo "usage: run4.sh compile4 | runb <pk> <dirs> [reps] [rounds] [nh]"
