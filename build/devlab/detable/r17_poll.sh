#!/bin/bash
set +e
R=/workspace/dsh/reports/det
V=/workspace/dsh/variants
echo "=== r15 build chain ==="
cat $V/r15.stamps 2>/dev/null || echo "  (no stamps)"
[ -f $V/r15.done ] && echo "r15.done YES" || echo "r15.done NO"
echo "=== 编译错误（若有）==="
grep -nE 'error:|Error [0-9]+|undefined reference|No such file|fatal error' $V/v380-cvixed/logs/build.log 2>/dev/null | head -8
echo "=== install ==="
tail -2 $V/v380-cvixed/logs/install.log 2>/dev/null
ls -l $V/v380-cvixed/install/vendors/customize/op_api/lib/libcust_opapi.so 2>/dev/null | awk '{print "  so:",$5,"B"}'
echo "=== kernel .o ==="
find $V/v380-cvixed/proj/build_out -name '*.o' 2>/dev/null | wc -l
echo "=== r16 ==="
[ -f $R/r16.done ] && echo "r16.done YES" || echo "r16.done NO"
grep -E '^  ==>|!!!|MISSING|^\[|OUTBIN|A=|同|异' $R/r16.log 2>/dev/null | tail -30
echo "=== procs ==="; ps -ef | grep -E 'driver2|r16_|r15_chain' | grep -v grep | head -4
echo "=== lock ==="; cat /workspace/dsh/npu.lock/owner 2>/dev/null || echo "lock free"
