#!/bin/bash
# build_ub.sh —— **私有**构建树（ab/proj_ub + ab/pinstall/<name>），不碰共享的 diag/proj 与 diag/install。
#   为什么要有它：机器上现在有四个代理同时在用 diag/proj 与 diag/install（2026-11-22 16:2x 实测：
#   我的快照刚 cp 完，install 已被别人换掉，跑出来 1280/1280 mismatch）⇒ A/B 交替必须自己一套目录。
#   build_ub.sh <name>         后台启动构建（日志 ab/logs_ub/<name>.log）
#   build_ub.sh <name> bg      真正干活那一半
R=/workspace/dsh/wr/ab
if [ "$2" != "bg" ]; then
  mkdir -p $R/logs_ub
  setsid bash $R/build_ub.sh "$1" bg > $R/logs_ub/$1.log 2>&1 &
  echo "LAUNCHED $1"
  exit 0
fi
name=$1
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
P=$R/proj_ub
L=$R/logs_ub
IROOT=$R/pinstall/$name
rm -rf $P/build $IROOT
mkdir -p $IROOT
echo "=== kernel md5 (staged) ==="
md5sum $P/op_kernel/radius.cpp $P/op_host/radius.cpp
echo "=== cmake configure ==="
cmake -S $P -B $P/build -DCANNJUDGE_COMPILE_JOBS=8 > $L/cmake_$name.log 2>&1
echo "configure rc=$?"
tail -3 $L/cmake_$name.log
echo "=== build ==="
cmake --build $P/build --parallel 8 --target binary package > $L/build_$name.log 2>&1
echo "build rc=$?"
grep -nE 'error:' $L/build_$name.log | head -20
tail -4 $L/build_$name.log
echo "=== install ==="
RUN=$(ls $P/build_out/*.run $P/build/*.run 2>/dev/null | head -1)
echo "RUN=$RUN"
bash $RUN --quiet --nox11 --install-path=$IROOT > $L/install_$name.log 2>&1
echo "install rc=$?"
md5sum $P/op_kernel/radius.cpp | cut -d' ' -f1 > $IROOT/kernel_md5.txt
cat $IROOT/kernel_md5.txt
ls $IROOT/vendors/custom/op_api/lib 2>/dev/null
ls $IROOT/vendors/custom/op_api/include 2>/dev/null
echo "=== BUILD DONE $name ==="
