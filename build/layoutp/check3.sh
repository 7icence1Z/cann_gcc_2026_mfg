set +e
for V in v563-lay-novg-nig v565-lay-novg v564-lay-alwvg v558-lay-nigrid v511-f2cast; do
  D=/workspace/dsh/variants/$V
  echo "== $V"
  grep -hE 'BUILD_RC=' $D/logs/build.log 2>/dev/null | head -1
  grep -hE 'install rc=' $D/logs/h64.log 2>/dev/null | head -1
  md5sum $D/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o 2>/dev/null | cut -c1-32,34-
done
echo CHECKDONE
