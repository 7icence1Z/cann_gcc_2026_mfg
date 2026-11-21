#!/bin/bash
# _gen.sh -- msopgen project for FixpipeQ8, then drop in the hand-written kernel
# and host.  The kernel entry symbol is patched to whatever snake name msopgen
# actually generated, so a name guess can never cost a 15-minute build.
set -e
B=/workspace/dsh/builds/c2ub
source /usr/local/Ascend/ascend-toolkit/set_env.sh
rm -rf "$B/proj"
cd "$B"
msopgen gen -i files/q8.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out proj -op FixpipeQ8 > "$B/gen.log" 2>&1
echo "gen rc=$?"
echo "--- generated ---"
ls -1 "$B/proj/op_kernel" "$B/proj/op_host"
KS=$(ls "$B"/proj/op_kernel/*.cpp 2>/dev/null | head -1)
HS=$(ls "$B"/proj/op_host/*.cpp 2>/dev/null | head -1)
KT=$(ls "$B"/proj/op_kernel/*.h 2>/dev/null | head -1)
ENTRY=$(basename "$KS" .cpp)
echo "KERNEL_SRC=$KS  ENTRY=$ENTRY  HOST_SRC=$HS  TILING_H=$KT"
cp -f "$B/files/q8_tiling.h" "$B/proj/op_kernel/"
cp -f "$B/files/q8_tiling.h" "$B/proj/op_host/"
cp -f "$B/files/q8_k.cpp" "$KS"
cp -f "$B/files/q8.host.cpp" "$HS"
sed -i "s/__KENTRY__/$ENTRY/g" "$KS"
echo "--- dropped in ---"
ls -1 "$B/proj/op_kernel" "$B/proj/op_host"
grep -n "__global__ __aicore__ void" "$KS" | head -3
