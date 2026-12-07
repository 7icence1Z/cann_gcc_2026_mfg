# -*- coding: utf-8 -*-
""" [v2106] 40-thread true-sync gate for ops/radius/v2106-csr-runmerge-firstk
Base = build/v2104_gate/_run_v2104_child.py (67 cases, 40-thread real-sync A/B)
Patches:
  * PKG / OUTD / json name -> v2106
  * probe slots extended to ids 0..23 (g_pb2[8] for ids 16..23, value-sum accumulation)
  * new counters printed & parsed:
        rm_runs (id16 = sum of merged runs per cell)
        rm_cells(id17 = sum of non-empty cells per cell)
        fk_q    (id18 = #queries processed under the layered First-K path)
        fk_done (id19 = #queries that filled k in the head segment)
        fk_tail (id20 = #queries that had to redo the full-al tail)
"""
import io
import os
import sys
import subprocess

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'build', 'v2104_gate', '_run_v2104_child.py')
OUTD = os.path.join(ROOT, 'build', 'v2106_gate', '_out')
os.makedirs(OUTD, exist_ok=True)
GEN = os.path.join(ROOT, 'build', 'v2106_gate', '_run_v2106_child.py')

with io.open(SRC, encoding='utf-8', newline='') as f:
    src = f.read()

def rep(old, new, cnt=1):
    global src
    n = src.count(old)
    if n != cnt:
        raise SystemExit('patch anchor %r found %d times (want %d)' % (old[:60], n, cnt))
    src = src.replace(old, new)

rep("PKG = 'v2104-combo-c3c6-csr'", "PKG = 'v2106-csr-runmerge-firstk'")
rep("OUTD = r'D:\\cann_gcc_2026_mfg\\build\\v2104_gate\\_out'", "OUTD = r'%s'" % OUTD)
rep("v2104_child.json", "v2106_child.json")

# ---- probe slot extension (ids 16..23) ----
rep("static thread_local long long g_pb[16] = {0};",
    "static thread_local long long g_pb[16] = {0};\n"
    "static thread_local long long g_pb2[8] = {0};")
rep("    if (id < 0 || id >= 16) { return; }",
    "    if (id < 0) { return; }\n"
    "    if (id >= 16) { if (id < 24) { g_pb2[id - 16] += v; } return; }")
rep("std::vector<long long> pbv(40 * 16, 0),",
    "std::vector<long long> pbv(40 * 16, 0), pbv2(40 * 8, 0),")
rep("                for (int i = 0; i < 16; ++i) { pbv[t * 16 + i] = g_pb[i]; }",
    "                for (int i = 0; i < 16; ++i) { pbv[t * 16 + i] = g_pb[i]; }\n"
    "                for (int i = 0; i < 8; ++i) { pbv2[t * 8 + i] = g_pb2[i]; }")
rep("        long long pb[16] = {0},",
    "        long long pb[16] = {0}, pb2[8] = {0},")
rep("            for (int i = 0; i < 24; ++i) {\n                pbu[i] += pbu_v[t * 24 + i];",
    "            for (int i = 0; i < 8; ++i) { pb2[i] += pbv2[t * 8 + i]; }\n"
    "            for (int i = 0; i < 24; ++i) {\n                pbu[i] += pbu_v[t * 24 + i];")
rep('''        std::printf(" | batch_qbn:");''',
    '''        std::printf(" | v2106 rm_runs=%lld rm_cells=%lld fk_q=%lld fk_done=%lld fk_tail=%lld",
                    pb2[0], pb2[1], pb2[2], pb2[3], pb2[4]);
        std::printf(" | batch_qbn:");''')

# ---- python side: parse + print ----
rep('''        mus = re.search(r'used_spOK:([^|]*)', note[1])''',
    '''        mrm = re.search(r'rm_runs=(\\d+) rm_cells=(\\d+) fk_q=(\\d+) fk_done=(\\d+) fk_tail=(\\d+)', note[1])
        if mrm is not None:
            RMC[name] = tuple(int(mrm.group(i)) for i in (1, 2, 3, 4, 5))
        mus = re.search(r'used_spOK:([^|]*)', note[1])''')
rep('''    PREFIX = {}; PART = {}; GS = {}; CP = {}''',
    '''    PREFIX = {}; PART = {}; GS = {}; CP = {}; RMC = {}''')
rep('''        print('      PROBE %s   used(spOK)=%s%s' % (prb, pus, pxt))''',
    '''        print('      PROBE %s   used(spOK)=%s%s' % (prb, pus, pxt))
        _rm = RMC.get(name)
        if _rm is not None:
            print('      v2106 rm_runs=%d rm_cells=%d (merge %.2fx)  fk_q=%d fk_done=%d fk_tail=%d'
                  % (_rm[0], _rm[1], (float(_rm[1]) / _rm[0]) if _rm[0] else 0.0, _rm[2], _rm[3], _rm[4]))''')

with io.open(GEN, 'w', encoding='utf-8', newline='\n') as f:
    f.write(src)
print('generated', GEN, len(src))
rc = subprocess.call([sys.executable, '-X', 'utf8', '-B', GEN] + sys.argv[1:])
sys.exit(rc)
