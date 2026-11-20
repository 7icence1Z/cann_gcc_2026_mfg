#!/bin/bash
# 12 — Stage 1c: find the actual ascendc compile rule (custom command) that
# invokes bisheng for a .cpp -> .o, and the ascendc link rule -> .so
set +e
VER=/usr/local/Ascend/cann-9.2.1/aarch64-linux
CM=$VER/tikcpp/ascendc_kernel_cmake

echo "===== 1. who mentions bisheng ====="
grep -rn 'bisheng' $CM --include='*.cmake' | head -30

echo
echo "===== 2. who mentions cce-aicore-arch ====="
grep -rn 'cce-aicore-arch' $CM --include='*.cmake' | head -30

echo
echo "===== 3. function.cmake: ascendc compile rule context ====="
grep -n -E 'add_custom_command|ascendc_compile|COMPILE_OPTIONS|--cce-aicore|ascendc\.so|LINK_LIBRARY|MAKE_SHARED|_intf_pub' \
     $CM/legacy_modules/function.cmake | head -60

echo
echo "===== 4. function.cmake lines 100-200 ====="
sed -n '100,200p' $CM/legacy_modules/function.cmake

echo
echo "===== 5. legacy host_config.cmake (soc -> core type) ====="
grep -n -E 'c220|910|SOC|CORE|core_type|AIV|AIC' $CM/legacy_modules/host_config.cmake | head -40
