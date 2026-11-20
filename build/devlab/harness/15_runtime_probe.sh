#!/bin/bash
# 15 — Stage 2 recon: what runtime entry points exist for launching a custom
# AI-core kernel without torch?  (aclnn opapi / acop / kernel direct launch)
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
AH=${ASCEND_HOME_PATH:-/usr/local/Ascend/ascend-toolkit/latest}
echo "ASCEND_HOME_PATH=$AH"
echo "ASCEND_OPP_PATH=$ASCEND_OPP_PATH"

echo
echo "===== 1. acl headers ====="
ls $AH/include 2>/dev/null | head -30
echo "--- acl/ subdir ---"
ls $AH/include/acl 2>/dev/null | head -20

echo
echo "===== 2. launch-ish symbols in acl headers ====="
grep -rhn -E '^\s*(aclError|acl[a-zA-Z]*)\s+acl(rt|op|nn)[A-Za-z]*\(' $AH/include/acl/*.h 2>/dev/null \
  | grep -E 'LaunchKernel|RegisterAllKernel|aclopExecute|aclopCreateKernel|Binary' | head -20

echo
echo "===== 3. exported launch symbols in libascendcl.so ====="
for so in $(find $AH -name 'libascendcl.so' 2>/dev/null | head -1); do
  echo "lib: $so"
  nm -D --defined-only $so 2>/dev/null | grep -E 'LaunchKernel|RegisterAllKernel|aclopExecute|aclopCreateKernel|aclnn' | awk '{print "  "$3}' | sort | head -40
done

echo
echo "===== 4. aclnn custom-op surface ====="
find $AH -name 'aclnn*.h' 2>/dev/null | head -10
find $AH -name 'libcust_opapi*' -o -name 'libopapi*' 2>/dev/null | head -10
find $AH -name 'libaclnn_*.so' 2>/dev/null | head -5

echo
echo "===== 5. msopgen help ====="
msopgen gen --help 2>&1 | head -45
