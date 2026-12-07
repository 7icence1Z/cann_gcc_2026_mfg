#!/bin/bash
set +e
R=/workspace/run_9502
for T in v2136 v2325 v2325_b4; do
  J=$R/inst/$T/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius
  echo "=== $T ==="
  ls $J/*.json 2>/dev/null | head
  for f in $J/*.json; do
    echo "-- $f"
    python3 -c "
import json,sys
d=json.load(open('$f'))
print('kernelName',d.get('kernelName'))
print('keys',[k['tilingKey'] for k in d.get('kernelList',[])])
" 2>/dev/null
  done
done
echo "=== pkgtest logs ==="
ls -l $R/reports/pkg/*/ 2>/dev/null | head -40
