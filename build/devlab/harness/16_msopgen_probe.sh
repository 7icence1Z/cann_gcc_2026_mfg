#!/bin/bash
# 16 — Stage 2 recon 2: msopgen input IR format + generated project layout
# + aclnn custom-op runtime entry (libcust_opapi) + kernel-direct-launch API.
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
AH=${ASCEND_HOME_PATH:-/usr/local/Ascend/ascend-toolkit/latest}
MS=$(python3 -c 'import msopgen,os;print(os.path.dirname(msopgen.__file__))' 2>/dev/null)
echo "msopgen pkg = $MS"

echo
echo "===== 1. msopgen package tree (top) ====="
ls $MS 2>/dev/null
echo "--- any sample/template json ---"
find $MS -name '*.json' 2>/dev/null | head -20

echo
echo "===== 2. IR json schema hints (grep in msopgen) ====="
grep -rn -E '"op"|input_desc|output_desc|attr_desc|"input"|"output"' $MS --include='*.py' 2>/dev/null | head -25

echo
echo "===== 3. templates dir ====="
find $MS -maxdepth 3 -type d 2>/dev/null | head -30

echo
echo "===== 4. aclnn / kernel-launch runtime API in headers ====="
for h in acl_rt.h acl_rt_api.h acl_rt_compile.h acl_op.h; do
  echo "----- $h -----"
  grep -n -E 'aclrtBinaryLoad|aclrtBinaryGetFunction|aclrtLaunchKernel|aclrtFuncHandle|aclrtBinHandle|aclrtRegisterAllKernel|aclopExecuteV2|aclopCreateKernel' \
       $AH/include/acl/$h 2>/dev/null | head -20
done

echo
echo "===== 5. cust_opapi present? ====="
find $AH -name 'libcust_opapi*' 2>/dev/null | head
ls $AH/opp/vendors 2>/dev/null
