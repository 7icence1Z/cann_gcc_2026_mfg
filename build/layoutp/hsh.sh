set +e
for V in v563-lay-novg-nig v564-lay-alwvg v565-lay-novg; do
  echo "$V $(md5sum /workspace/dsh/variants/$V/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/Radius_22c53a4a18159d4472122ada819cb76f.o 2>/dev/null | cut -c1-12)"
done
echo HSHDONE
