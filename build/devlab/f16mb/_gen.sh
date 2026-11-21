#!/bin/bash
# _gen.sh -- (re)generate the 5-op msopgen project for the f16mb micro-bench and
# drop in the verbatim-CORE kernels + thin hosts.
#   A = verbatim baseline (hash anchor)
#   M = +five d2 passes, fp32, 2048 lanes
#   N = +five d2 passes, fp16 (half views), +1 cast back
#   P = +ONE fp32 pass (unit price)
#   Q = +2 fp32->half casts, five half passes, 1 half->fp32 cast back
set -e
B=/workspace/dsh/builds/f16mb
source /usr/local/Ascend/ascend-toolkit/set_env.sh
rm -rf "$B/proj"
cd "$B"
msopgen gen -i files/radius_faith_a.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out proj -op RadiusFaithA > "$B/gen_a.log" 2>&1
echo "gen A rc=$?"
msopgen gen -i files/radius_faith_m.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out proj -op RadiusFaithM -m 1 > "$B/gen_m.log" 2>&1
echo "gen M rc=$?"
msopgen gen -i files/radius_faith_n.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out proj -op RadiusFaithN -m 1 > "$B/gen_n.log" 2>&1
echo "gen N rc=$?"
msopgen gen -i files/radius_faith_p.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out proj -op RadiusFaithP -m 1 > "$B/gen_p.log" 2>&1
echo "gen P rc=$?"
msopgen gen -i files/radius_faith_q.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out proj -op RadiusFaithQ -m 1 > "$B/gen_q.log" 2>&1
echo "gen Q rc=$?"

cp -f "$B/files/radius_faith_tiling.h" "$B/proj/op_kernel/"
cp -f "$B/files/radius_faith_a.cpp" "$B/proj/op_kernel/"
cp -f "$B/files/radius_faith_m.cpp" "$B/proj/op_kernel/"
cp -f "$B/files/radius_faith_n.cpp" "$B/proj/op_kernel/"
cp -f "$B/files/radius_faith_p.cpp" "$B/proj/op_kernel/"
cp -f "$B/files/radius_faith_q.cpp" "$B/proj/op_kernel/"
cp -f "$B/files/radius_faith_a.host.cpp" "$B/proj/op_host/radius_faith_a.cpp"
cp -f "$B/files/radius_faith_m.host.cpp" "$B/proj/op_host/radius_faith_m.cpp"
cp -f "$B/files/radius_faith_n.host.cpp" "$B/proj/op_host/radius_faith_n.cpp"
cp -f "$B/files/radius_faith_p.host.cpp" "$B/proj/op_host/radius_faith_p.cpp"
cp -f "$B/files/radius_faith_q.host.cpp" "$B/proj/op_host/radius_faith_q.cpp"

echo "--- op_kernel ---"
ls -l "$B/proj/op_kernel"
echo "--- op_host ---"
ls -l "$B/proj/op_host"
