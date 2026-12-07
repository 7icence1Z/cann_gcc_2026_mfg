#!/bin/bash
# _v414_gen.sh — (re)generate the 7-op msopgen project and drop in the
# verbatim-CORE kernels + thin hosts.  Only touches /workspace/dsh/builds/v414-faith.
#   A = baseline   B = +1 CompareScalar   C = v417 V_S barrier swap
#   D = v416 NB 4096 (DD==2)   E = +2 CompareScalar   F = +4 CompareScalar
set -e
B=/workspace/dsh/builds/v414-faith
source /usr/local/Ascend/ascend-toolkit/set_env.sh
rm -rf "$B/proj"
cd "$B"
msopgen gen -i radius_faith_a.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out proj -op RadiusFaithA > "$B/gen_a.log" 2>&1
echo "gen A rc=$?"
msopgen gen -i radius_faith_b.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out proj -op RadiusFaithB -m 1 > "$B/gen_b.log" 2>&1
echo "gen B rc=$?"
msopgen gen -i radius_faith_c.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out proj -op RadiusFaithC -m 1 > "$B/gen_c.log" 2>&1
echo "gen C rc=$?"
msopgen gen -i radius_faith_d.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out proj -op RadiusFaithD -m 1 > "$B/gen_d.log" 2>&1
echo "gen D rc=$?"
msopgen gen -i radius_faith_e.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out proj -op RadiusFaithE -m 1 > "$B/gen_e.log" 2>&1
echo "gen E rc=$?"
msopgen gen -i radius_faith_f.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out proj -op RadiusFaithF -m 1 > "$B/gen_f.log" 2>&1
msopgen gen -i radius_faith_g.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out proj -op RadiusFaithG -m 1 > "$B/gen_g.log" 2>&1
echo "gen G rc=$?"
msopgen gen -i radius_faith_h.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out proj -op RadiusFaithH -m 1 > "$B/gen_h.log" 2>&1
echo "gen H rc=$?"
msopgen gen -i radius_faith_i.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out proj -op RadiusFaithI -m 1 > "$B/gen_i.log" 2>&1
echo "gen I rc=$?"
msopgen gen -i radius_faith_j.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out proj -op RadiusFaithJ -m 1 > "$B/gen_j.log" 2>&1
echo "gen J rc=$?"

cp -f "$B/files/radius_faith_tiling.h" "$B/proj/op_kernel/"
cp -f "$B/files/radius_faith_a.cpp" "$B/proj/op_kernel/"
cp -f "$B/files/radius_faith_b.cpp" "$B/proj/op_kernel/"
cp -f "$B/files/radius_faith_c.cpp" "$B/proj/op_kernel/"
cp -f "$B/files/radius_faith_d.cpp" "$B/proj/op_kernel/"
cp -f "$B/files/radius_faith_e.cpp" "$B/proj/op_kernel/"
cp -f "$B/files/radius_faith_f.cpp" "$B/proj/op_kernel/"
cp -f "$B/files/radius_faith_g.cpp" "$B/proj/op_kernel/"
cp -f "$B/files/radius_faith_h.cpp" "$B/proj/op_kernel/"
cp -f "$B/files/radius_faith_i.cpp" "$B/proj/op_kernel/"
cp -f "$B/files/radius_faith_j.cpp" "$B/proj/op_kernel/"
cp -f "$B/files/radius_faith_a.host.cpp" "$B/proj/op_host/radius_faith_a.cpp"
cp -f "$B/files/radius_faith_b.host.cpp" "$B/proj/op_host/radius_faith_b.cpp"
cp -f "$B/files/radius_faith_c.host.cpp" "$B/proj/op_host/radius_faith_c.cpp"
cp -f "$B/files/radius_faith_d.host.cpp" "$B/proj/op_host/radius_faith_d.cpp"
cp -f "$B/files/radius_faith_e.host.cpp" "$B/proj/op_host/radius_faith_e.cpp"
cp -f "$B/files/radius_faith_f.host.cpp" "$B/proj/op_host/radius_faith_f.cpp"
cp -f "$B/files/radius_faith_g.host.cpp" "$B/proj/op_host/radius_faith_g.cpp"
cp -f "$B/files/radius_faith_h.host.cpp" "$B/proj/op_host/radius_faith_h.cpp"
cp -f "$B/files/radius_faith_i.host.cpp" "$B/proj/op_host/radius_faith_i.cpp"
cp -f "$B/files/radius_faith_j.host.cpp" "$B/proj/op_host/radius_faith_j.cpp"

echo "--- op_kernel ---"
ls -l "$B/proj/op_kernel"
echo "--- op_host ---"
ls -l "$B/proj/op_host"
