#!/bin/bash
# _gen.sh -- (re)generate the single-op msopgen project for HbmStream and drop in
# the one hand-written kernel + host (overwriting the generated skeletons).
set -e
B=/workspace/dsh/builds/hbm
source /usr/local/Ascend/ascend-toolkit/set_env.sh
rm -rf "$B/proj"
cd "$B"
msopgen gen -i files/hbm.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out proj -op HbmStream > "$B/gen.log" 2>&1
echo "gen rc=$?"
ls -l "$B/proj/op_kernel" "$B/proj/op_host"
cp -f "$B/files/hbm_tiling.h" "$B/proj/op_kernel/"
cp -f "$B/files/hbm_tiling.h" "$B/proj/op_host/"
cp -f "$B/files/hbm_k.cpp" "$B/proj/op_kernel/hbm_stream.cpp"
cp -f "$B/files/hbm.host.cpp" "$B/proj/op_host/hbm_stream.cpp"
rm -f "$B/proj/op_kernel/hbmstream.cpp" "$B/proj/op_host/hbmstream.cpp"
echo "--- dropped in ---"
ls -l "$B/proj/op_kernel" "$B/proj/op_host"
# kernel entry MUST be the snake name of the op, else build.sh fails with
# "infer compile info" instead of an obvious name error.
grep -n "hbm_stream" "$B/proj/op_kernel/hbm_stream.cpp" | head -5
