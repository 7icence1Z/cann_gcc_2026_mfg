#!/bin/bash
# c2 — reproduce and quantify the small-n FAIL of the v363 vector arm (wv1/wv64 vs wvoff)
set +e
S=/workspace/dsh/c2
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
BASE=/workspace/dsh/variants
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
for V in wvoff wv1 wv64; do
  I=$BASE/$V/install/vendors/customize
  echo "########## $V  n=128 bx=4 K=16 dense  (3 reps) ##########"
  LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 ASCEND_CUSTOM_OPP_PATH=$I \
    VAR_NAME=$V timeout 120 $S/driver3 20 16 128 2 $(cat $S/absweep/A128/r.txt) 4 4 3 $S/absweep/A128 fp32 2>&1 | tail -6
done
echo "########## wvoff at n=192 / n=256 for comparison ##########"
for T in A192 A256; do
  I=$BASE/wvoff/install/vendors/customize
  echo "--- wvoff $T ---"
  LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 ASCEND_CUSTOM_OPP_PATH=$I \
    VAR_NAME=wvoff timeout 120 $S/driver3 20 16 $(grep -E "^$T[[:space:]]" $S/abcfg.txt | awk '{print $2}') 2 $(cat $S/absweep/$T/r.txt) 4 4 3 $S/absweep/$T fp32 2>&1 | tail -3
done
