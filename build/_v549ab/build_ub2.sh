#!/bin/bash
# build_ub2.sh —— **真正私有**的构建树（2026-11-22 19:2x 新开）。
#   为什么又要一套：`ab/proj_ub` 现在被另一个代理（`c3-hunt`，日志 `logs_ub/v580c3h.log`）共用，
#   19:1x 实测到两次踩踏：① `v585` 首编 `ld.lld: cannot open ..._mix_aiv_0.o`（build 目录被别人 rm -rf）；
#   ② 重编后 `kernel md5 (staged) = 8bbde6ce`（**别人的内核**），装出来的 `pinstall/v585` 不是我们的。
#   ⇒ 本脚本把 `proj_ub` 搬到 `ab_ubdeep/proj_ub`（只有我用）；**安装树仍写共享的 `ab/pinstall/<name>`**
#     （名字是唯一的，`ab2.sh run5` 不用改）。
#   build_ub2.sh <name>        后台启动构建（日志 ab/logs_ub/<name>.log）
#   build_ub2.sh <name> bg     真正干活那一半
R=/workspace/dsh/wr/ab
R2=/workspace/dsh/wr/ab_ubdeep
if [ "$2" != "bg" ]; then
  mkdir -p $R/logs_ub
  setsid bash $R2/build_ub2.sh "$1" bg > $R/logs_ub/$1.log 2>&1 &
  echo "LAUNCHED $1"
  exit 0
fi
name=$1
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
P=$R2/proj_ub
L=$R/logs_ub
IROOT=$R/pinstall/$name
rm -rf $P/build $P/build_out $IROOT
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
echo "=== kernel md5 (end) ==="
md5sum $P/op_kernel/radius.cpp | cut -d' ' -f1 | tee $IROOT/kernel_md5.txt
ls $IROOT/vendors/custom/op_api/lib 2>/dev/null
ls $IROOT/vendors/custom/op_api/include 2>/dev/null
echo "=== BUILD DONE $name ==="
