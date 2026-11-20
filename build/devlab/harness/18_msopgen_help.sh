#!/bin/bash
# 18 — msopgen compile/sim help + build.sh + valid compute units
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
MS=/usr/local/Ascend/cann-9.2.1/python/site-packages/msopgen

echo "===== 1. msopgen compile --help ====="
msopgen compile --help 2>&1 | head -30
echo
echo "===== 2. msopgen sim --help ====="
msopgen sim --help 2>&1 | head -40

echo
echo "===== 3. build.sh template ====="
cat $MS/new_op_project_template/custom_op/build.sh

echo
echo "===== 4. valid compute units (transform.json / config) ====="
head -60 $MS/config/transform.json 2>/dev/null
grep -rn -E 'ai_core-|ascend910b3|compute_unit' $MS/interface/*.py 2>/dev/null | head -20
