# -*- coding: utf-8 -*-
"""单用例 token 级差异定位（复用 xband_pc.py 编好的 exe；参数化 shape）。"""
import importlib.util
import io
import os
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
OUTD = os.path.join(HERE, '_run')
spec = importlib.util.spec_from_file_location('ab2dt', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_dbg_%d.txt' % os.getpid())

# name n m d k r dtype ign same half
NAME, N, M, D, K, R, DT, IGN, SAME, HALF = ('dbg-d2', 20480, 2048, 2, 8, 9.6, 'f32', False, False, 400)
BN = 40
if len(sys.argv) > 1:
    N, M, K, R = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), float(sys.argv[4])
if len(sys.argv) > 5:
    D, DT = int(sys.argv[5]), sys.argv[6]
nq_per_cell = max(1, M * min(80, 40) // 80)
_nm, c = ab.case_of(NAME, N, M, D, K, R, ign=IGN, dtype=DT, seed=1234, same=SAME, half=HALF)


def toks(path):
    return io.open(path, 'rb').read().split()


def parse(path, k):
    t = toks(path)
    E = int(t[0])
    o0 = [int(x) for x in t[1:1 + E]]
    o1 = [int(x) for x in t[1 + E:1 + 2 * E]]
    return E, o0, o1


res = {}
for tag, exe in (('A_c', '_v2003-c4c5-xband_A_c.exe'), ('B_c', '_v2003-c4c5-xband_B_c.exe'),
                 ('B_p', '_v1996-all8-d2gmask_B_p.exe')):
    p = os.path.join(OUTD, exe)
    o = os.path.join(OUTD, 'dbg.%s.txt' % tag)
    r, err = ab.run(p, c, o, BN)
    io.open(os.path.join(OUTD, 'dbg.%s.err' % tag), 'w', encoding='utf-8', newline='\n').write(err or '')
    if r is None:
        print('%-4s 运行失败 %s' % (tag, err[:300]))
        sys.exit(1)
    res[tag] = parse(o, K)
    E = res[tag][0]
    st = ab.parse_stat(err)
    for ln in (err or '').split('\n'):
        if ln.startswith('XBD') or ln.startswith('CANARY'):
            print('   %s' % ln)
    print('%-4s E=%d vec=%s get=%s set=%s xb=%s/%s/%s/%s' %
          (tag, E, st.get('vec'), st.get('get'), st.get('set'),
           st.get('xb_cells'), st.get('xb_buckets'), st.get('xb_fallback'), st.get('xb_q')))

E, a0, a1 = res['A_c']
_, b0, b1 = res['B_c']
_, p0, p1 = res['B_p']
print('A_c vs B_p 不同行 = %d / %d' % (sum(1 for r in range(E // K) if
      (a0[r*K:(r+1)*K], a1[r*K:(r+1)*K]) != (p0[r*K:(r+1)*K], p1[r*K:(r+1)*K])), E // K))
bad = [r for r in range(E // K) if (b0[r*K:(r+1)*K], b1[r*K:(r+1)*K]) != (p0[r*K:(r+1)*K], p1[r*K:(r+1)*K])]
print('B_c vs B_p 不同行 = %d / %d' % (len(bad), E // K))
for r in bad[:4]:
    print('  行 %d 父 o0=%s' % (r, p0[r*K:(r+1)*K]))
    print('  行 %d 本 o0=%s' % (r, b0[r*K:(r+1)*K]))
    print('  行 %d 父 o1=%s' % (r, p1[r*K:(r+1)*K]))
    print('  行 %d 本 o1=%s' % (r, b1[r*K:(r+1)*K]))
