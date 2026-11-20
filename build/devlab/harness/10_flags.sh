#!/bin/bash
# 10 — Stage 1: recover the platform's exact AI-core compile command line
# from the CANN cmake modules (source of truth), not by guessing.
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
VER=/usr/local/Ascend/cann-9.2.1/aarch64-linux
CM=$VER/tikcpp/ascendc_kernel_cmake

echo "===== 0. cmake module tree ====="
find $CM -maxdepth 3 -type f -name '*.cmake' 2>/dev/null | sort
echo "--- sizes ---"
find $CM -maxdepth 3 -type f -name '*.cmake' -printf '%10s  %p\n' 2>/dev/null | sort -n

echo
echo "===== 1. bisheng_intf.cmake (full) ====="
cat $CM/legacy_modules/bisheng_intf.cmake 2>/dev/null

echo
echo "===== 2. ascendc.cmake: flag-bearing lines ====="
grep -n -E 'cce-aicore|bisheng|ccec|-x +cce|add_compile_options|add_definitions|set\(ASCENDC|COMPILE_OPTION|COMPILE_FLAGS|--cce|std=c\+\+|O[0-9s]|Wno-' \
     $CM/ascendc.cmake 2>/dev/null | head -120
