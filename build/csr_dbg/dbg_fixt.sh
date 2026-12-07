#!/bin/bash
set +e
R=/workspace/run_9502
echo "== prep/bins =="
ls -la $R/reports/prep/bins 2>/dev/null
echo "== c6p =="
ls -la $R/reports/prep/bins/c6p 2>/dev/null
echo "== c2a12 =="
ls -la $R/reports/lattJ/bins/c2a12 2>/dev/null
echo "== judge_fix =="
find $R/reports/judge_fix -maxdepth 2 -type f | head -40
echo "== msprof_j =="
find $R/reports/msprof_j -maxdepth 3 | head -40
echo "== diff v2325 vs v2325_b4 (kernel) =="
diff -u $R/inst/v2325/proj/op_kernel/radius.cpp $R/inst/v2325_b4/proj/op_kernel/radius.cpp | head -80
echo "== diff v2325 vs v2325_b4 (host) =="
diff -u $R/inst/v2325/proj/op_host/radius.cpp $R/inst/v2325_b4/proj/op_host/radius.cpp | head -120
echo "== md5 =="
md5sum $R/inst/v2325/proj/op_kernel/radius.cpp $R/inst/v2325_b4/proj/op_kernel/radius.cpp
md5sum $R/inst/v2325/proj/op_host/radius.cpp $R/inst/v2325_b4/proj/op_host/radius.cpp
echo "== b4 build log tail =="
tail -30 $R/inst/v2325_b4/logs/build.log
