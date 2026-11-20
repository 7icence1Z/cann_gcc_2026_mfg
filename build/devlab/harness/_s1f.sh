D=/usr/local/Ascend/cann-9.2.1/compiler/tikcpp/ascendc_kernel_cmake
echo '=== A. the fwk path used by this build: how does it map ascend910b -> arch? ==='
grep -rnE 'ascend910b' $D/fwk_modules --include=*.py --include=*.cmake --include=*.json --include=*.ini 2>/dev/null | cut -c1-200 | head -12
echo
echo '=== B. any config file carrying arch strings ==='
grep -rlE 'dav-c220|dav-c310|ascend910b' $D/fwk_modules $D/../ 2>/dev/null | grep -vE '\.pyc' | head -12
echo
echo '=== C. the legacy block that owns dav-c220, in full ==='
sed -n '1,70p' $D/legacy_modules/bisheng_intf.cmake
