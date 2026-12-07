#!/bin/bash
set +e
R=/workspace/run_9502
echo "=== host diff v2325 vs v2325_b4 ==="
diff $R/src_v2325/op_host/radius.cpp $R/src_v2325_b4/op_host/radius.cpp
echo "=== kernel diff ==="
diff $R/src_v2325/op_kernel/radius.cpp $R/src_v2325_b4/op_kernel/radius.cpp | head -20
echo "=== bn in kernel ==="
grep -n "bn\b" $R/src_v2325_b4/op_kernel/radius.cpp | head -40
echo "=== who crashed 507035 ==="
ls -lt $R/reports | head -20
grep -rla "507035" $R/logs $R/reports/*/*.log 2>/dev/null | head -20
