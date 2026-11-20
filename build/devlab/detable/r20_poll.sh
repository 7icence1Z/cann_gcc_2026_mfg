#!/bin/bash
set +e
R=/workspace/dsh/reports/det
V=/workspace/dsh/variants
echo "=== r15b build ==="; cat $V/r15b.stamps 2>/dev/null || echo "  (none)"
[ -f $V/r15b.done ] && echo "r15b.done YES" || echo "r15b.done NO"
echo "=== build errors ==="
grep -nE 'error:|Error [0-9]+|undefined reference|No such file|fatal error' $V/bdim20/logs/build.log 2>/dev/null | head -6
echo "=== build.log tail ==="; tail -3 $V/bdim20/logs/build.log 2>/dev/null
echo "=== install ==="; grep -o 'INSTALL_RC=[0-9]*' $V/bdim20/logs/install.log 2>/dev/null; tail -2 $V/bdim20/logs/install.log 2>/dev/null
ls -l $V/bdim20/install/vendors/customize/op_api/lib/libcust_opapi.so 2>/dev/null | awk '{print "  so:",$5,"B"}'
echo "=== r19 ==="
[ -f $R/r19.done ] && echo "r19.done YES" || echo "r19.done NO"
grep -E '^  ==>|\[c|!!!|MISSING' $R/r19.log 2>/dev/null | tail -12
echo "--- last rows ---"; tail -6 $R/r19.tsv 2>/dev/null | awk -F'\t' '{printf "  %-16s rd=%s %s med=%7s min=%7s rc=%s %s mm=%s out=%s\n",$1,$2,$3,$14,$15,$11,$12,$13,$17}'
echo "=== procs ==="; ps -ef | grep -E 'driver2|r19_|r15b_chain' | grep -v grep | head -3
echo "=== lock ==="; cat /workspace/dsh/npu.lock/owner 2>/dev/null || echo "lock free"
echo "=== time ==="; date +%H:%M:%S
