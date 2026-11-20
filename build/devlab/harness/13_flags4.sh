#!/bin/bash
# 13 — Stage 1d: the device_project sub-build is what actually emits the
# bisheng AI-core command line. Dump its CMakeLists + platform file.
set +e
VER=/usr/local/Ascend/cann-9.2.1/aarch64-linux
CM=$VER/tikcpp/ascendc_kernel_cmake

echo "===== 1. device_project tree ====="
find $CM/device_project -maxdepth 3 -type f 2>/dev/null | sort

echo
echo "===== 2. device_project/CMakeLists.txt ====="
cat $CM/device_project/CMakeLists.txt 2>/dev/null

echo
echo "===== 3. platform .cmake in device_project (compile line) ====="
for f in $(find $CM/device_project -name '*.cmake' 2>/dev/null); do
  echo "----- $f -----"
  grep -n -E 'add_library|target_|set\(CMAKE_|COMPILER|ascendc|cce-|_intf_pub|BUILD_MODE' $f | head -40
done
