#!/bin/bash
# _gen.sh -- (re)generate the single-op msopgen project for idxrig and drop in
# the one hand-written kernel + host (overwriting the generated skeletons).
set -e
B=/workspace/dsh/builds/idxrig
source /usr/local/Ascend/ascend-toolkit/set_env.sh
rm -rf "$B/proj"
cd "$B"
msopgen gen -i files/idxrig.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out proj -op IdxRig > "$B/gen.log" 2>&1
echo "gen rc=$?"
echo "--- generated ---"
ls -l "$B/proj/op_kernel" "$B/proj/op_host"
cp -f "$B/files/idxrig_tiling.h" "$B/proj/op_kernel/"
cp -f "$B/files/idxrig_tiling.h" "$B/proj/op_host/"
cp -f "$B/files/idxrig_k.cpp" "$B/proj/op_kernel/idx_rig.cpp"
cp -f "$B/files/idxrig.host.cpp" "$B/proj/op_host/idx_rig.cpp"
rm -f "$B/proj/op_kernel/idxrig.cpp" "$B/proj/op_host/idxrig.cpp"
echo "--- dropped in ---"
ls -l "$B/proj/op_kernel" "$B/proj/op_host"
grep -n "IdxRig\|idxrig" "$B/proj/op_host/idx_rig.cpp" | head -5
