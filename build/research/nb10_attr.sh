set +e
for N in v373-ntab v381-nb1024 v381-nb512; do
  V=/workspace/dsh/variants/$N/install/vendors/customize
  echo "### $N"
  md5sum $V/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o 2>/dev/null
  md5sum $V/op_api/lib/libcust_opapi.so 2>/dev/null
  ls $V/op_impl/ai_core/tbe/kernel/ascend910b/radius/ | head
done
echo "== strings probe: which kernel .o is loaded at runtime? =="
echo "== check ASCEND_CUSTOM_OPP_PATH honoured: compare .o sizes/hashes =="
