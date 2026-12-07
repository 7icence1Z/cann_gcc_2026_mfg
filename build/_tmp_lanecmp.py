import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
OUT = 'build/v2145_lane_out'
ARGS = ['61440', '5120', '3', '64', '0.1000', '0', '0']
OPS = ['Adds', 'Muls', 'Maxs', 'Mins', 'Add', 'Sub', 'Mul', 'Duplicate']


def run(exe):
    p = subprocess.run([exe] + ARGS, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    if p.returncode != 0:
        print(exe, 'FAILED', p.returncode, (p.stderr or '')[-300:])
        return None
    return p.stdout


def parse(txt):
    kv = dict(re.findall(r'(\w+)=(-?\d+)', txt))
    reg = opl = None
    for ln in txt.split('\n'):
        if ln.startswith('REG '):
            reg = [[int(x) for x in blk.split()] for blk in ln[4:].split('|')[:8]]
        if ln.startswith('OPL '):
            opl = [[int(x) for x in blk.split()] for blk in ln[4:].split('|')[:8]]
    return kv, reg, opl


a = run(os.path.join(OUT, '_base.exe'))
b = run(os.path.join(OUT, '_v2145_c5.exe'))
if a is None or b is None:
    sys.exit(1)
ka, ra, oa = parse(a)
kb, rb, ob = parse(b)
nq = int(kb.get('nqsum', 1))
ta = sum(r[0] for r in ra)
tb = sum(r[0] for r in rb)
print('parent: lane_total=%d  lane/query=%.0f  nq=%d  spok=%s qsArm=%s'
      % (ta, ta / float(nq), nq, ka.get('spok_cells'), ka.get('qsArm')))
print('v2145 : lane_total=%d  lane/query=%.0f  spok=%s qsArm=%s'
      % (tb, tb / float(nq), kb.get('spok_cells'), kb.get('qsArm')))
print('delta : %+d lanes  (%+.2f%%)  %+.1f lane/query'
      % (tb - ta, 100.0 * (tb - ta) / ta, (tb - ta) / float(nq)))
print('\n%-12s %12s %12s %12s %10s' % ('op', 'parent', 'v2145', 'delta', 'delta/q'))
for i, o in enumerate(OPS):
    va, vb = sum(oa[i]), sum(ob[i])
    print('%-12s %12d %12d %+12d %+10.1f' % (o, va, vb, vb - va, (vb - va) / float(nq)))
print('%-12s %12d %12d %+12d %+10.1f'
      % ('SUM', sum(sum(x) for x in oa), sum(sum(x) for x in ob),
         sum(sum(x) for x in ob) - sum(sum(x) for x in oa),
         (sum(sum(x) for x in ob) - sum(sum(x) for x in oa)) / float(nq)))
print('\n%-12s %12s %12s' % ('region', 'parent', 'v2145'))
NAME = ['entry', 'S1 bbox', 'S2 hist', 'S3 reduce', 'S4 reorder', 'S5 fill', 'S5 query', 'S6 rows']
for r in range(8):
    print('%-12s %12d %12d %+d' % (NAME[r], ra[r][0], rb[r][0], rb[r][0] - ra[r][0]))
print('\nDBG parent:', {k: v for k, v in ka.items() if k.startswith('d')})
print('DBG v2145 :', {k: v for k, v in kb.items() if k.startswith('d')})
