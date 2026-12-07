set +e
V=/workspace/dsh/variants/v566-lay-d2nig
ls -l $V/logs/ 2>/dev/null
tail -3 $V/logs/build.log 2>/dev/null
grep -hE 'BUILD_RC=' $V/logs/build.log 2>/dev/null
pgrep -af 'v566' | head -3
ls $V | tr '\n' ' '
echo
md5sum $V/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o 2>/dev/null | cut -c1-12
echo P566
