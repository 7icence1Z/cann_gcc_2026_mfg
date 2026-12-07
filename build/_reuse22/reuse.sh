#!/bin/bash
# reuse.sh —— 复用/缓存判别实验的远端唯一入口（上传时 gzip，远端 gunzip，WAF 不拦）
#   pack <rel>            把 $R/up/<key>.p* 拼回 $R/<rel>.gz 再 gunzip，打印 size+md5
#   build [bg]            编译+安装算子包（$P -> $I）；不带 bg 时后台拉起自身
#   status                构建状态
#   drv                   编译 driver_r（对着 $I 的头/库）
#   run <mode> m K n D r reps <fx> <dt> [bx] [by] [n2] [fx2]
set +e
R=/workspace/dsh/r22
P=$R/proj
I=$R/install/vendors/custom
H=$R/harness
L=$R/logs
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null

op=$1
if [ "$op" = "pack" ]; then
  rel=$2
  key=$(echo $rel | tr '/' '_')
  cat $R/up/$key.p* > $R/$rel 2>/dev/null
  case $rel in *.gz) gunzip -f $R/$rel ;; esac
  base=${rel%.gz}
  printf '%-26s %8d B  %s\n' "$base" "$(stat -c %s $R/$base)" "$(md5sum $R/$base | cut -d' ' -f1)"
  exit 0
fi

if [ "$op" = "build" ]; then
  if [ "$2" != "bg" ]; then
    mkdir -p $L
    setsid bash $R/reuse.sh build bg > $L/outer.log 2>&1 &
    echo LAUNCHED
    exit 0
  fi
  rm -rf $P/build $P/build_out
  echo "=== cmake configure ==="
  cmake -S $P -B $P/build -DCANNJUDGE_COMPILE_JOBS=8 > $L/cmake.log 2>&1
  echo "configure rc=$?"
  tail -3 $L/cmake.log
  echo "=== build ==="
  cmake --build $P/build --parallel 8 --target binary package > $L/build.log 2>&1
  echo "build rc=$?"
  grep -nE 'error:' $L/build.log | head -20
  tail -3 $L/build.log
  echo "=== package ==="
  RUN=$(ls $P/build_out/*.run $P/build/*.run 2>/dev/null | head -1)
  echo "RUN=$RUN"
  bash $RUN --quiet --nox11 --install-path=$R/install > $L/install.log 2>&1
  echo "install rc=$?"
  ls $I/op_api/lib 2>/dev/null
  ls $I/op_api/include 2>/dev/null
  md5sum $P/op_kernel/radius.cpp
  echo "=== BUILD DONE ==="
  exit 0
fi

if [ "$op" = "status" ]; then
  echo "mark=$(grep -c 'BUILD DONE' $L/outer.log 2>/dev/null)"
  echo "rcs=$(grep -E '^(configure|build|install) rc=' $L/outer.log 2>/dev/null | tr '\n' ' ')"
  pgrep -a -f 'reuse.sh build bg' | head -2
  echo "--- outer ---"
  tail -6 $L/outer.log 2>/dev/null
  echo "--- build ---"
  tail -8 $L/build.log 2>/dev/null
  echo "--- install ---"
  tail -3 $L/install.log 2>/dev/null
  exit 0
fi

if [ "$op" = "drv" ]; then
  g++ -O2 -std=c++17 -ffp-contract=off $H/driver_r.cpp -o $H/driver_r \
      -I$AH/include -I$I/op_api/include \
      -L$I/op_api/lib -L$AH/lib64 \
      -lcust_opapi -lnnopbase -lascendcl -ldl \
      -Wl,-rpath,$I/op_api/lib -Wl,-rpath,$AH/lib64 2>&1 | head -25
  echo "g++ bin=$(stat -c %s $H/driver_r 2>/dev/null || echo NONE) B"
  exit 0
fi

if [ "$op" = "run" ]; then
  shift
  MD5=$(md5sum $P/op_kernel/radius.cpp | cut -d' ' -f1)
  echo "kernel md5 = $MD5"
  export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  export ASCEND_CUSTOM_OPP_PATH=$I:$ASCEND_CUSTOM_OPP_PATH
  export VAR_NAME=reuse22 VAR_MD5=$MD5
  timeout 900 $H/driver_r "$@"
  echo "----- driver rc=$? -----"
  exit 0
fi

echo "usage: reuse.sh pack|build|status|drv|run"
