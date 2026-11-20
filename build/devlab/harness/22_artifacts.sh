#!/bin/bash
# 22 — inspect build artifacts: run package options, aclnn entry signature,
# kernel .o, and how the package lays out when installed.
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
P=/workspace/dsh/builds/harness-addcustom/proj
O=$P/build_out

echo "===== 1. op_kernel artifacts ====="
find $O/op_kernel -type f | sort
echo "--- sizes ---"
find $O/op_kernel -type f -printf '%10s %p\n' | sort -n | tail -10

echo
echo "===== 2. autogen: aclnn entry header + list ====="
ls $O/autogen | head -30
echo "--- aclnn_add_custom.h if any ---"
find $O/autogen -name '*add_custom*' | sort
for f in $(find $O/autogen -name 'aclnn_add_custom.h' | head -1); do
  echo "----- $f -----"; cat "$f"
done

echo
echo "===== 3. exported aclnn symbols from libcust_opapi.so ====="
nm -D --defined-only $O/op_host/libcust_opapi.so 2>/dev/null | grep -i addcustom | head -20

echo
echo "===== 4. run package json + help ====="
cat $O/custom_opp_openEuler_aarch64.run.json
echo "--- run --help ---"
bash $O/custom_opp_openEuler_aarch64.run --help 2>&1 | head -30
