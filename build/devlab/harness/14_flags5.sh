#!/bin/bash
# 14 — device_project lives under legacy_modules (ASCENDC_KERNEL_CMAKE_DIR=.../legacy_modules)
set +e
VER=/usr/local/Ascend/cann-9.2.1/aarch64-linux
LM=$VER/tikcpp/ascendc_kernel_cmake/legacy_modules

echo "===== 1. tree ====="
find $LM/device_project -maxdepth 3 -type f 2>/dev/null | sort

echo
echo "===== 2. CMakeLists.txt ====="
cat $LM/device_project/CMakeLists.txt 2>/dev/null

echo
echo "===== 3. all .cmake under device_project ====="
find $LM/device_project -name '*.cmake' | while read f; do
  echo "----- $f -----"
  cat "$f"
done
