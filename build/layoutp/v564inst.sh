set +e
V=/workspace/dsh/variants/v564-lay-alwvg
find $V -name 'Radius_*.o' | head -5
bash /workspace/dsh/scripts/h64_install.sh $V 2>&1 | tail -3
md5sum $V/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/Radius_22c53a4a18159d4472122ada819cb76f.o 2>/dev/null | cut -c1-12
echo V564INST
