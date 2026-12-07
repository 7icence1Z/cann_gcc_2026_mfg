set +e
echo "=== c8n1880 null pair (v511 vs v561) ==="
cat /workspace/dsh/lay/ab_c8n1880_8x30.log 2>/dev/null | head -20
echo
echo "=== build chain tail ==="
grep -E 'build start|done 0|BUILD_RC|ALLDONE|error:' /workspace/dsh/scripts/lay_work.log | tail -8
echo
for N in v511-f2cast v561-lay-align64 v559-lay-movef2 v557-lay-swap v560-lay-shell v558-lay-nigrid v556-lay-null; do
  D=/workspace/dsh/variants/$N/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius
  if [ -d $D ]; then
    printf '%-20s %s\n' "$N" "$(md5sum $D/*.o 2>/dev/null | awk '{printf "%s(%s) ", substr($1,1,8), substr($2,length($2)-2)}')"
  else
    printf '%-20s NO INSTALL\n' "$N"
  fi
done
echo
echo "=== .text size + shell symbol (v560) ==="
O=/workspace/dsh/variants/v560-lay-shell/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/Radius_22c53a4a18159d4472122ada819cb76f.o
readelf -S $O 2>/dev/null | grep -A1 ' .text' | head -4
echo "shell symbol:"; nm $O 2>/dev/null | grep -i shell; echo "(empty = DCE'd)"
echo
echo "=== driver sanity: does an inert variant differ at all? ==="
ls -l /workspace/dsh/lay/ab_*.log
