#!/bin/bash
# c2 — probe the four research builds
set +e
S=/workspace/dsh/c2
echo "== date =="; date
echo "== build progress =="; cat $S/logs/build_all.progress 2>&1
for N in wv1 wvoff wvu wv64; do
  V=/workspace/dsh/variants/$N
  echo "--- $N ---"
  ls -l $S/logs/build_$N.done 2>&1 | tail -1
  grep -E 'BUILD_RC|gen rc|Error|error:|custom_opp' $S/logs/build_$N.log 2>/dev/null | tail -6
  ls -l $V/proj/build_out/custom_opp_openEuler_aarch64.run 2>&1 | tail -1
  ls -l $V/install/vendors/customize/op_api/lib/libcust_opapi.so 2>&1 | tail -1
done
