#!/bin/bash
# build_ms.sh —— msbulk 私有构建（proj_ms → pinstall/<name>），不碰 proj_ub / proj_qq / diag/install
#   build_ms.sh <name>         后台启动（日志 logs_ms/<name>p.log）
#   build_ms.sh <name> bg      真正干活
R=/workspace/dsh/wr/ab
if [ "$2" != "bg" ]; then
  mkdir -p $R/logs_ms
  setsid bash $R/build_ms.sh "$1" bg > $R/logs_ms/${1}p.log 2>&1 &
  echo "LAUNCHED $1"
  exit 0
fi
name=$1
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
P=$R/proj_ms
L=$R/logs_ms
IROOT=$R/pinstall/$name
mkdir -p $L
rm -rf $P/build $P/build_out $IROOT
mkdir -p $IROOT
echo "kernel/host md5 (staged):"
md5sum $P/op_kernel/radius.cpp $P/op_host/radius.cpp
echo "cmake configure"
cmake -S $P -B $P/build -DCANNJUDGE_COMPILE_JOBS=8 > $L/cmake_${name}p.log 2>&1
echo "configure rc=$?"
tail -3 $L/cmake_${name}p.log
echo "build"
cmake --build $P/build --parallel 8 --target binary package > $L/build_${name}p.log 2>&1
echo "build rc=$?"
grep -nE 'error:' $L/build_${name}p.log | head -20
tail -4 $L/build_${name}p.log
echo "install"
RUN=$(ls $P/build_out/*.run $P/build/*.run 2>/dev/null | head -1)
echo "RUN=$RUN"
bash $RUN --quiet --nox11 --install-path=$IROOT > $L/install_${name}p.log 2>&1
echo "install rc=$?"
md5sum $P/op_kernel/radius.cpp | cut -d' ' -f1 > $IROOT/kernel_md5.txt
cat $IROOT/kernel_md5.txt
ls $IROOT/vendors/custom/op_api/lib 2>/dev/null
echo "BUILD DONE $name"
