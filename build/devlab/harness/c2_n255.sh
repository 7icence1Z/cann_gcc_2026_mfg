#!/bin/bash
# (1) localise the n=255 mismatch on the below-gate path (bx=1 by=4 fp16, n<256);
# (2) tell us whether the baseline kernel or my oracle is wrong on that corner.
set +e
S=/workspace/dsh/c2
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=/workspace/dsh/variants/v373-ntab/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
cd $S
D=$S/nsweep/N255
echo "== before =="; ls -l $D
R=$(cat $D/r.txt)
OUT=$(LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 ASCEND_CUSTOM_OPP_PATH=$I \
  timeout 180 $S/driver3 20 16 255 2 $R 1 4 5 $D fp16 2>&1)
echo "== run =="; echo "$OUT"
echo "== after =="; ls -l $D
for F in $D/*.bin; do
  case "$F" in *ref.bin) continue;; esac
  echo "== diff ref vs $F =="
  python3 $S/diffbins.py $D/ref.bin $F 16
done
