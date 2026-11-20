F=/usr/local/Ascend/cann-9.2.1/compiler/tikcpp/ascendc_kernel_cmake/legacy_modules/bisheng_intf.cmake
echo "=== total $(wc -l < $F) lines ==="
echo '=== the dav-c220 blocks (this is what an Ascend 910B kernel compiles as) ==='
grep -n 'dav-c220' $F
echo '--- context ---'
sed -n "$(grep -n 'dav-c220' $F | head -1 | cut -d: -f1),+16p" $F
echo
echo '=== which target does ascend910b select? ==='
grep -nE 'ascend910b|ASCEND_COMPUTE_UNIT|c220|aiv_intf_pub' $F | cut -c1-200 | head -20
echo
echo '=== devkit version header content ==='
H=/usr/local/Ascend/cann-9.2.1/include/version/asc_devkit_version.h
ls -l $H 2>/dev/null && cat $H 2>/dev/null | grep -vE '^\s*\*|^/\*|^\s*$' | head -20
