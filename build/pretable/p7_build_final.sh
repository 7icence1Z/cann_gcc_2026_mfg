#!/bin/bash
# p7 — 补齐 v435-pretable 的真机全量编译（last time gen rc=108: proj 目录已存在），并做反汇编核查。
set +e
REP=/workspace/dsh/reports
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
V=/workspace/dsh/variants/v435-pretable
{
echo "=== p7 $(date -u +%H:%M:%S) ==="
rm -rf $V/proj $V/install; mkdir -p $V/logs
msopgen gen -i $V/radius.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out $V/proj -op Radius > $V/logs/gen.log 2>&1
echo "  gen rc=$?"
cp -f $V/src/op_kernel/radius.cpp          $V/proj/op_kernel/radius.cpp
cp -f $V/src/op_kernel/radius_tiling.h     $V/proj/op_kernel/radius_tiling.h
cp -f $V/src/op_kernel/tiling_key_radius.h $V/proj/op_kernel/tiling_key_radius.h
cp -f $V/src/op_host/radius.cpp            $V/proj/op_host/radius.cpp
( cd $V/proj && timeout 1200 bash build.sh > $V/logs/build.log 2>&1 ); echo "  BUILD_RC=$?"
grep -nE 'error:|fatal error' $V/logs/build.log | head -6
rm -rf $V/install; mkdir -p $V/install
( cd $V && ./proj/build_out/custom_opp_openEuler_aarch64.run --quiet --nox11 --install-path=$V/install > $V/logs/install.log 2>&1 ); echo "  install rc=$?"
echo "  --- kernel .o ---"
for o in $(ls $V/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o 2>/dev/null); do
  echo "    $(basename $o) $(stat -c%s $o) B md5=$(md5sum $o | cut -c1-32)"
done
echo "  --- host .so ---"
ls -l $V/install/vendors/customize/op_api/lib/libcust_opapi.so 2>/dev/null | awk '{print "    opapi", $5}'
ls -l $V/install/vendors/customize/op_impl/ai_core/tbe/*.so 2>/dev/null | awk '{print "    "$9, $5}'
echo "  --- 注册容量立即数（8256 = 0x2040）---"
so=$(ls $V/install/vendors/customize/op_impl/ai_core/tbe/*optiling*.so $V/install/vendors/customize/op_impl/ai_core/tbe/libcust_optiling.so 2>/dev/null | head -1)
echo "    so=$so"
if [ -n "$so" ]; then
  objdump -d --no-show-raw-insn "$so" 2>/dev/null | grep -E '#0x2040|#0x800\b' | head -6
  echo "    TilingFunc 里的栈上 8KB 拷贝？（查 8192 及以上 sub sp / memcpy 调用）"
  objdump -d --no-show-raw-insn "$so" 2>/dev/null | awk '/<_ZN8optiling10TilingFunc/,/^$/' | grep -E 'sub[ \t]+sp|bl[ \t]+.*(memcpy|memset)' | head -8
fi
echo "=== p7 done $(date -u +%H:%M:%S) ==="
} 2>&1 | tee $REP/p7.log
