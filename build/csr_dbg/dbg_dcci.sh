#!/bin/bash
# Task2: v2325-us4-slim + DataCacheCleanAndInvalid(gCN) right before the pCN cross-core readback syncAll
set +e
R=/workspace/run_9502
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
rm -rf $R/src_v2331d
cp -r $R/src_v2325_b4 $R/src_v2331d
python3 /tmp/patch_dcci.py $R/src_v2331d/op_kernel/radius.cpp
bash $R/build.sh $R/src_v2331d v2331d > /tmp/bv2331d.log 2>&1
echo "build rc=$? $(tail -3 /tmp/bv2331d.log | head -c 400)"
if [ -d "$R/inst/v2331d/install/vendors/customize" ]; then
  bash $R/pkgtest.sh v2331d > /tmp/pkg_v2331d.log 2>&1
  echo "== pkgtest v2331d =="
  grep -a -E '^CELL' /tmp/pkg_v2331d.log
fi
echo ALLDONE
