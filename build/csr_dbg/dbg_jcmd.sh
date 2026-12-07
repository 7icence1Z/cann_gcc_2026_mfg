#!/bin/bash
set +e
R=/workspace/run_9502
echo "=== scripts mentioning c4_j/c6_j ==="
grep -rln "c6_j\|c4_j" $R/*.sh /tmp/*.sh 2>/dev/null
echo "=== lines ==="
grep -rn "c4_j\|c5_j\|c6_j\|c1_j\|c3_j" $R/*.sh /tmp/*.sh 2>/dev/null | head -40
echo "=== mp.log error lines ==="
for f in $R/reports/msprof_j/v2325_b4/c4_j_PipeUtilization/mp.log $R/reports/msprof_j/v2325/c6_j_PipeUtilization/mp.log; do
  echo "---- $f"
  grep -a "507035\|errorStr\|errcode\|subErrType\|pc start" $f | head -6
done
echo "=== msprof_j dirs ==="
ls $R/reports/msprof_j/v2325_b4/ $R/reports/msprof_j/v2325/
