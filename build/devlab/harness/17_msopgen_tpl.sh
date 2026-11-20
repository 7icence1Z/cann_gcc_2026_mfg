#!/bin/bash
# 17 — msopgen IR json template + project skeleton (what files must be edited)
set +e
MS=/usr/local/Ascend/cann-9.2.1/python/site-packages/msopgen

echo "===== 1. IR_json.json template ====="
cat $MS/json_template/IR_json.json

echo
echo "===== 2. project template tree ====="
find $MS/new_op_project_template/custom_op -type f | sort

echo
echo "===== 3. op_host template (cmake + def) ====="
for f in $(find $MS/new_op_project_template/custom_op -type f -name '*.cmake' -o -type f -name 'CMakeLists.txt' | sort); do
  echo "----- $f -----"; cat "$f"
done
