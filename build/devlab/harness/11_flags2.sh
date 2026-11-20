#!/bin/bash
# 11 — Stage 1b: how the platform maps SOC_VERSION -> c220 AIV, and what
# ascendc.cmake itself does (it is tiny; the work lives in fwk/legacy modules).
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
VER=/usr/local/Ascend/cann-9.2.1/aarch64-linux
CM=$VER/tikcpp/ascendc_kernel_cmake
DK=$VER

echo "===== 0. ascendc.cmake (full) ====="
cat $CM/ascendc.cmake

echo
echo "===== 1. ASCENDC_DEVKIT_PATH / version header location ====="
echo "guess: $DK/include/version/asc_devkit_version.h"
ls -l $DK/include/version/asc_devkit_version.h 2>&1
cat $DK/include/version/asc_devkit_version.h 2>/dev/null | head -30

echo
echo "===== 2. which of the 17 include dirs actually exist? ====="
for d in asc/impl/adv_api asc/impl/basic_api asc/impl/c_api asc/impl/basic_api/reg_compute \
         asc/impl/simt_api asc/impl/utils asc asc/include asc/include/adv_api \
         asc/include/basic_api asc/include/aicpu_api asc/include/c_api \
         asc/include/basic_api/reg_compute asc/include/simt_api asc/include/utils \
         tikcpp/tikcfw tikcpp/tikcfw/interface tikcpp/tikcfw/impl; do
  if [ -d "$DK/$d" ]; then printf '  EXISTS  %s\n' "$d"; else printf '  MISSING %s\n' "$d"; fi
done

echo
echo "===== 3. SOC_VERSION -> intf target mapping (grep) ====="
grep -rn -E 'c220_aiv_intf_pub|ascend910b3|ascend910B3|ASCEND910B|SOC_VERSION' \
     $CM/fwk_modules/config.cmake $CM/fwk_modules/func.cmake $CM/legacy_modules/function.cmake \
     $CM/fwk_modules/device_task.cmake 2>/dev/null | grep -v '^\s*#' | head -60

echo
echo "===== 4. device_task.cmake (full) ====="
cat $CM/fwk_modules/device_task.cmake
