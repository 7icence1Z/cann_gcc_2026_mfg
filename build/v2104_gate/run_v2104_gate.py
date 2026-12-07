""" [v2104] 40-thread true-sync gate for ops/radius/v2104-combo-c3c6-csr
Combines all 44 cases from build/v2102_gate/_run_child.py (c3/c4/c5 + c6-k25/c6-k31)
plus extra v2103 c6 kW boundary/coverage cases (k in [5, 31], n in [1024, 8192],
ign/same/hot/dense/fail-closed).
"""
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'build', 'v2102_gate', '_run_child.py')
OUTD = os.path.join(ROOT, 'build', 'v2104_gate', '_out')
os.makedirs(OUTD, exist_ok=True)
GEN = os.path.join(ROOT, 'build', 'v2104_gate', '_run_v2104_child.py')

with io.open(SRC, encoding='utf-8') as f:
    src = f.read()

src = src.replace("PKG = 'v2102-c3-csr-unlock'", "PKG = 'v2104-combo-c3c6-csr'")
src = src.replace(
    "OUTD = 'D:\\\\cann_gcc_2026_mfg\\\\build\\\\v2102_gate\\\\_out_child'",
    "OUTD = r'%s'" % OUTD,
)
src = src.replace("v2102_child.json", "v2104_child.json")
# Fix unw0/unw1 check to read aligned o0p instead of unaligned out vector
src = src.replace(
    "if (out[(size_t)t] == -999) { ++unw0; }\n        if (out[(size_t)(m * k + t)] == -999) { ++unw1; }",
    "if (o0p[(size_t)t] == -999) { ++unw0; }\n        if (o0p[(size_t)(m * k + t)] == -999) { ++unw1; }",
)
# v2102+ emits probe id=10 twice per core (pfx=80 when hit)
src = src.replace("_pfxok = (_pfx == 40) if _ht else (_pfx == 0)", "_pfxok = (_pfx in (40, 80)) if _ht else (_pfx == 0)")

EXTRA_CASES = """    ('c6-k31'        ,   8192,  16000, 2,   31, 0.126, 0, 0, 0, 0, 1, 32, 1024),
    # ---- [v2104] extra v2103 c6 kW cases (D=2, fp32, (k&7)!=0, n in [1024,8192], k in [5,31]) ----
    ('c6-k5-m9k'     ,   2048,   9000, 2,    5, 0.126, 0, 0, 0, 0, 1, 32, 1024),
    ('c6-k5-m8k-fb'  ,   2048,   8000, 2,    5, 0.126, 0, 0, 0, 0, 0,  0,    0),
    ('c6-k7-n4k'     ,   4096,   8000, 2,    7, 0.126, 0, 0, 0, 0, 1, 32, 1024),
    ('c6-k9-n4k'     ,   4096,  12000, 2,    9, 0.126, 0, 0, 0, 0, 1, 32, 1024),
    ('c6-k10-n4k'    ,   4096,  12000, 2,   10, 0.126, 0, 0, 0, 0, 1, 32, 1024),
    ('c6-k13-n6k'    ,   6000,  16000, 2,   13, 0.126, 0, 0, 0, 0, 1, 32, 1024),
    ('c6-k15-n6k'    ,   6000,  16000, 2,   15, 0.126, 0, 0, 0, 0, 1, 32, 1024),
    ('c6-k17-n6k'    ,   6000,  16000, 2,   17, 0.126, 0, 0, 0, 0, 1, 32, 1024),
    ('c6-k19-n8k'    ,   8192,  16000, 2,   19, 0.126, 0, 0, 0, 0, 1, 32, 1024),
    ('c6-k21-n4k'    ,   4096,  10000, 2,   21, 0.126, 0, 0, 0, 0, 1, 32, 1024),
    ('c6-k23-n4k'    ,   4096,  10000, 2,   23, 0.126, 0, 0, 0, 0, 1, 32, 1024),
    ('c6-k29-n8k'    ,   8192,  16000, 2,   29, 0.126, 0, 0, 0, 0, 1, 32, 1024),
    ('c6-k15-n1024'  ,   1024,   6000, 2,   15, 0.126, 0, 0, 0, 0, 1, 32, 1024),
    ('c6-k15-ign'    ,   4096,   8000, 2,   15, 0.150, 0, 1, 1, 0, 1, 32, 1024),
    ('c6-k15-same'   ,   4096,   8000, 2,   15, 0.126, 0, 0, 1, 0, 1, 32, 1024),
    ('c6-k15-hot'    ,   4096,   8000, 2,   15, 0.126, 0, 0, 0, 1, 1, 32, 1024),
    ('c6-k15-r050'   ,   4096,   8000, 2,   15, 0.500, 0, 0, 0, 0, 1, 32, 1024),
    ('c6-k15-r200'   ,   4096,   8000, 2,   15, 2.000, 0, 0, 0, 0, 0, 0, 0),
    ('c6-k4-fail'    ,   4096,   8000, 2,    4, 0.126, 0, 0, 0, 0, 0, 0, 0),
    ('c6-k15-n1023'  ,   1023,   8000, 2,   15, 0.126, 0, 0, 0, 0, 0, 0, 0),
    ('c6-k15-n8193'  ,   8193,   8000, 2,   15, 0.126, 0, 0, 0, 0, 0, 0, 0),
    ('c6-k15-f16-fb' ,   4096,   8000, 2,   15, 0.126, 1, 0, 0, 0, 0, 0, 0),
    ('c6-k15-d3-fb'  ,   4096,   8000, 3,   15, 0.126, 0, 0, 0, 0, 0, 0, 0),"""

anchor = "    ('c6-k31'        ,   8192,  16000, 2,   31, 0.126, 0, 0, 0, 0, 1, 32, 1024),"
if src.count(anchor) != 1:
    raise SystemExit('anchor mismatch: %d' % src.count(anchor))
src = src.replace(anchor, EXTRA_CASES)

with io.open(GEN, 'w', encoding='utf-8', newline='\n') as f:
    f.write(src)

import subprocess
rc = subprocess.call([sys.executable, '-X', 'utf8', '-B', GEN] + sys.argv[1:])
sys.exit(rc)
