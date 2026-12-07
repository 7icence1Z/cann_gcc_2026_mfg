set +e
P=/usr/local/Ascend/cann-9.2.1/aarch64-linux/asc/include/utils/tiling/platform/platform_ascendc.h
sed -n '155,215p' $P
echo "=== libs ==="
find /usr/local/Ascend/cann-9.2.1/aarch64-linux -name 'libplatform*' -o -name 'libtiling*' 2>/dev/null | head -10
ls /usr/local/Ascend/cann-9.2.1/aarch64-linux/asc/lib* 2>/dev/null | head -20
