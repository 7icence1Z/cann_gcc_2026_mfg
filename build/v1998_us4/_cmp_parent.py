# -*- coding: utf-8 -*-
"""拿同一个 case 文件同时喂 v1996（父包，逐查询串行）与本包，比 shim 向量发射数。

只证"发射数下降"，**不是时间证据**（本机无 NPU）。用法：
  python -B build/v1998_us4/_cmp_parent.py
"""
import io
import os
import sys
import subprocess

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)

# 复用 test_v1998 的 STUB / ab（避免第二份拷贝）
import importlib.util
spec = importlib.util.spec_from_file_location('tv', os.path.join(HERE, 'test_v1998.py'))

_ns = {'__file__': os.path.join(HERE, 'test_v1998.py'), '__name__': 'tvhead'}
_src = io.open(os.path.join(HERE, 'test_v1998.py'), encoding='utf-8').read()
exec(compile(_src.split('\ndef compose(')[0], 'tvhead', 'exec'), _ns, _ns)
ab, STUB, BEGIN, END = _ns['ab'], _ns['STUB'], _ns['BEGIN'], _ns['END']


def build(pkg, tag, outd=HERE):
    src = io.open(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'),
                  encoding='utf-8').read()
    core = src.split(BEGIN, 1)[1].split(END, 1)[0]
    tail = src.split(END, 1)[1]
    shim = io.open(ab.SHIM, encoding='utf-8').read()
    drv = io.open(os.path.join(HERE, 'drvE.cpp'), encoding='utf-8').read()
    parts = ['// 自动生成（_cmp_parent.py） %s' % pkg,
             ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, STUB, shim,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core, tail, drv]
    tu = os.path.join(outd, '_cmp_%s.cpp' % tag)
    io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
    exe = os.path.join(outd, '_cmp_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w',
                        '-I', os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel'),
                        '-o', exe, tu], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败 ' + pkg)
    return exe


def stats(err):
    tot, nq, ok = 0, 0, 0
    for ln in err.splitlines():
        s = ln.strip()
        if s.startswith('core '):
            d = {}
            for part in s.split('|')[1].split():
                if '=' in part:
                    k, v = part.split('=', 1)
                    try:
                        d[k] = int(v)
                    except ValueError:
                        pass
            tot += d.get('vec', 0)
            nq += d.get('nq', 0)
            ok += 1 if s.split('ok=')[1].split()[0] == '1' else 0
    return tot, nq, ok


CASES = ['c1-d3-f32-m75-k32-n1024-i0-bn12', 'c7-d3-f16-m75-k32-n1024-i0-bn12',
         'c8-by4-d2-f16-m328-k7-n512-i0-bn12', 'c8-by4-d2-f16-m328-k7-n1024-i0-bn12',
         'c8-by8-d2-f16-m256-k20-n1024-i0-bn12', 'c8-by4-d2-f16-m200-k10-n777-i0-bn12']

exP = build('v1996-all8-d2gmask', 'parent')
exN = build('v1998-us4-bd12-batch', 'new')
print('')
print('%-34s %-16s %-16s %s' % ('case', 'v1996 vec(core)', 'v1998 vec(core)', 'ratio'))
for c in CASES:
    cf = os.path.join(HERE, '_caseE_%s.txt' % c)
    if not os.path.isfile(cf):
        print('  %-32s (case 文件缺失，先跑 test_v1998.py)' % c)
        continue
    r = []
    for exe, tag in ((exP, 'P'), (exN, 'N')):
        op = os.path.join(HERE, '_cmpout_%s.%s.txt' % (c, tag))
        p = subprocess.run([exe, cf, op], capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        assert p.returncode == 0, (tag, p.returncode, (p.stderr or '')[-800:])
        r.append(stats(p.stderr or ''))
    (vp, nqp, okp), (vn, nqn, okn) = r
    print('%-34s %-16d %-16d %.2fx   (nq %d/%d, ok %d/%d)' %
          (c, vp, vn, (vp / vn if vn else 0), nqp, nqn, okp, okn))
