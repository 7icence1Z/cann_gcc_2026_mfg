set +e
AH=/usr/local/Ascend/ascend-toolkit/latest
echo "=== platform_ascendc.h ==="
find $AH -name 'platform_ascendc.h' 2>/dev/null | head -5
P=$(find $AH -name 'platform_ascendc.h' 2>/dev/null | head -1)
grep -nE 'GetCoreNum|GetCoreNumAiv|GetCoreNumAic|GetCoreNumVec|GetSocVersion|Version|class PlatformAscendC' $P | head -60
echo
echo "=== aclrt device capability ==="
grep -rn 'ACL_DEV_CAP\|aclrtGetDeviceCapability\|ACL_AICORE_NUM\|aclrtGetDeviceInfo' /usr/local/Ascend/cann-9.2.1/aarch64-linux/include/acl/*.h 2>/dev/null | head -30
echo
echo "=== soc version ==="
ls /usr/local/Ascend/ascend-toolkit/latest/compiler/data/platform_config/ 2>/dev/null | head -30
echo
cat /usr/local/Ascend/ascend-toolkit/latest/compiler/data/platform_config/ascend910b2.ini 2>/dev/null | head -40
