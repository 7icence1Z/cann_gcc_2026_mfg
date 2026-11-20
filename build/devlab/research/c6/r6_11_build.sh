#!/bin/bash
# r6_11 — 校验 + cmake 构建 + 安装
set +e
P=/workspace/dsh/c6/proj
echo "===== uploaded files ====="
cd $P && md5sum CMakeLists.txt op_host/CMakeLists.txt op_host/radius.cpp op_kernel/CMakeLists.txt op_kernel/radius.cpp op_kernel/radius_tiling.h op_kernel/tiling_key_radius.h
echo
echo "===== 期望 md5 ====="
cat /workspace/dsh/c6/manifest.txt
echo
echo "===== cmake configure ====="
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
rm -rf $P/build
cmake -S $P -B $P/build -DCANNJUDGE_COMPILE_JOBS=8 > /tmp/r6_cmake.log 2>&1
echo "configure rc=$?"
tail -6 /tmp/r6_cmake.log
echo
echo "===== build ====="
cmake --build $P/build --parallel 8 --target binary package > /tmp/r6_build.log 2>&1
echo "build rc=$?"
grep -nE '\berror\b' /tmp/r6_build.log | head -20
tail -20 /tmp/r6_build.log
echo
echo "===== artifacts ====="
find $P/build -name '*.run' 2>/dev/null
echo "----- rc=0 -----"
