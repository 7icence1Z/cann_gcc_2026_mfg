set +e
echo "=== env ==="
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
echo "ASCEND_HOME_PATH=$ASCEND_HOME_PATH"
echo "ASCEND_TOOLKIT_HOME=$ASCEND_TOOLKIT_HOME"
ls /usr/local/Ascend/
echo "=== find platform_ascendc.h ==="
find /usr/local/Ascend -name 'platform_ascendc.h' 2>/dev/null | head
echo "=== aclrtGetDeviceCapability sig ==="
sed -n '4000,4045p' /usr/local/Ascend/cann-9.2.1/aarch64-linux/include/acl/acl_rt.h
echo "=== aclrtDevAttr enum (VEC/AIC) ==="
grep -n 'ACL_DEV_ATTR' /usr/local/Ascend/cann-9.2.1/aarch64-linux/include/acl/acl_rt.h | head -40
