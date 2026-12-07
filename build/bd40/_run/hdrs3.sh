set +e
P=/usr/local/Ascend/cann-9.2.1/aarch64-linux/asc/include/tiling/platform/platform_ascendc.h
echo "=== $P ==="
grep -nE 'GetCoreNum|GetSocVersion|class |PlatformAscendC\(|GetPlatformInfo|GetCoreNumByType|CoreType' $P | head -60
echo
echo "=== manager / factory ==="
grep -n 'PlatformAscendCManager' -r /usr/local/Ascend/cann-9.2.1/aarch64-linux/asc/include/ 2>/dev/null | head -10
