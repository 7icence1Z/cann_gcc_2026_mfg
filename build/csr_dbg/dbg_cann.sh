#!/bin/bash
set +e
echo "== installed CANN =="
ls -d /usr/local/Ascend/* 2>/dev/null
echo "== set_env =="
grep -m5 "ASCEND_HOME\|cann-" /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
echo "== other toolkits =="
ls -d /usr/local/Ascend/ascend-toolkit/* 2>/dev/null
echo "== kernel meta json (f32) =="
cat /workspace/run_9502/inst/v2325_b4/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/Radius_815ed7957b416541c22117a9ed885284.json
