# -*- coding: utf-8 -*-
"""v2271 臂语义差异定位：小 case 逐槽对比 A（基线）与 B（臂）。"""
import importlib.util, io, os, sys, zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

spec2 = importlib.util.spec_from_file_location('gate', os.path.join(HERE, 'v2271_gate.py'))
gate = importlib.util.module_from_spec(spec2)
spec2.loader.exec_module(gate)

BN = int(sys.argv[1]) if len(sys.argv) > 1 else 40
print('compose...')
exA = gate.compose('A')
exB = gate.compose('B')

CASES = [
    ('allhit-r100', 2048, 8, 2, 64, 100.0, 'f16', 0, False, 10),
    ('r12-seed2', 2048, 8, 2, 64, 12.0, 'f16', 0, False, 10),
]
for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
    oA = os.path.join(gate.OUTD, 'dbg.%s.A.txt' % name)
    oB = os.path.join(gate.OUTD, 'dbg.%s.B.txt' % name)
    rA, eA = ab.run(exA, c, oA, BN)
    rB, eB = ab.run(exB, c, oB, BN)
    if rA is None or rB is None:
        print(name, 'RUN FAIL', (eA or '')[:80], (eB or '')[:80]); continue
    tA, tB = rA.split(), rB.split()
    for _ln in (eB or '').split('\n'):
        if _ln.startswith('[dbg]'):
            print('  ' + _ln.strip())
    rows = gate.parse_rows(eB)
    ent = sum(1 for x in rows if x.get('ok'))
    print('== %-24s 进臂=%d/%d  A_tok=%d B_tok=%d ==' % (name, ent, BN, len(tA), len(tB)))
    if len(tA) != len(tB):
        print('   token 数不同'); continue
    ntok = len(tA)
    per = (ntok - 1) // 2
    quad = per // (m * k) if m * k else 1
    diff = [t for t in range(ntok) if tA[t] != tB[t]]
    print('   差异 token = %d / %d' % (len(diff), ntok))
    for t in diff[:24]:
        plane = (t - 1) // per
        q = (t % per) // k
        s = t % k
        print('     plane%d q%-3d slot%-3d  A=%-8s B=%-8s' % (plane, q, s, tA[t].decode() if isinstance(tA[t], bytes) else tA[t], tB[t]))
