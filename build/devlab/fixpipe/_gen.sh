#!/bin/bash
# _gen.sh -- (re)generate the single-op msopgen project for FixPipeBw and drop in
# the one hand-written kernel + host (overwriting the generated skeletons).
set -e
B=/workspace/dsh/builds/fixpipe
source /usr/local/Ascend/ascend-toolkit/set_env.sh
rm -rf "$B/proj"
cd "$B"
msopgen gen -i files/fixpipe.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out proj -op FixPipeBw > "$B/gen.log" 2>&1
echo "gen rc=$?"
echo "--- generated ---"
ls -l "$B/proj/op_kernel" "$B/proj/op_host"
cp -f "$B/files/fixpipe_tiling.h" "$B/proj/op_kernel/"
cp -f "$B/files/fixpipe_tiling.h" "$B/proj/op_host/"
cp -f "$B/files/fixpipe_k.cpp" "$B/proj/op_kernel/fix_pipe_bw.cpp"
cp -f "$B/files/fixpipe.host.cpp" "$B/proj/op_host/fix_pipe_bw.cpp"
rm -f "$B/proj/op_kernel/fixpipebw.cpp" "$B/proj/op_host/fixpipebw.cpp"
echo "--- dropped in ---"
ls -l "$B/proj/op_kernel" "$B/proj/op_host"
# kernel entry MUST be the snake name of the op, else build.sh fails with
# "infer compile info" -- check it here instead of 20 minutes later.
grep -n "fix_pipe_bw" "$B/proj/op_kernel/fix_pipe_bw.cpp" | head -5
