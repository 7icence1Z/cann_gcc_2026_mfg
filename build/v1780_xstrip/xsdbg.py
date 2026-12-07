# -*- coding: utf-8 -*-
"""v1780 x-strip 语义定位（第二版）：每次建表打 x0/x1/invW/used，每次查询打窗口几何与命中，
再与 numpy 真解逐查询对账 ⇒ 定位是"窗口漏命中"还是"条带布局错"。

用法: python -B build/v1780_xstrip/xsdbg.py [k64|k128|ign] [--bn=1] [--nq=40]
"""
import importlib.util, io, os, subprocess, sys, zlib
import numpy as np
sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

PKG = 'v1780-c4-xstrip-sort'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = HERE
ab.CASE = os.path.join(OUTD, '_dbgcase.txt')

CASES = {
    'k64':  ('cells-c4like-k64', 20000, 6000, 2, 64, 6.0, 'f32', False, False, 400),
    'k128': ('cells-c4like-k128', 24576, 6144, 2, 128, 6.0, 'f32', False, False, 400),
    'ign':  ('cells-ign-k16', 20000, 20000, 2, 16, 6.0, 'f32', True, True, 400),
}

# 建表后：每组一行，带 t 映射的全部参数
GRP = (
    '    { const int gid = g_dbg_g++;\n'
    '      std::fprintf(stderr, "XBG g=%d used=%d al=%d off16=%d x0=%.9g x1=%.9g invW=%.9g ngap=%d\\n",\n'
    '                   gid, used, al, off[XS_N], (double)x0, (double)x1, (double)invW, 0); }\n')

# 每条查询：窗口几何 + 命中（hbuf 已排序）
QRY = (
    '            if (g_dbg_n < g_dbg_lim) { ++g_dbg_n;\n'
    '                std::fprintf(stderr, "XSQ i=%d qx=%.9g qy=%.9g bLo=%d bHi=%d L=%d R0=%d wl=%d nh=%d hv=%d:",\n'
    '                             (int)i, (double)qx, (double)qy, bLo, bHi, L, R0, wlen, nhh, hv);\n'
    '                for (int z = 0; z < hv; ++z) { std::fprintf(stderr, " %d", hbuf[z]); }\n'
    '                std::fprintf(stderr, "\\n");\n'
    '                if (g_dbg_z < 1 && hv == 0) { ++g_dbg_z;\n'
    '                    for (int z = L; z < R0 && z < L + 40; ++z) {\n'
    '                        std::fprintf(stderr, "XSL i=%d j=%d x=%.6g y=%.6g id=%d\\n", (int)i, z,\n'
    '                                     (double)sxA.GetValue((uint32_t)z), (double)syA.GetValue((uint32_t)z),\n'
    '                                     (int)sidA.GetValue((uint32_t)z)); } } }\n')

PROBE = '            if (canTile && count == 0) {\n                __gm__ int64_t *p0 = &a.o0[i * a.k];'
ANCHOR6 = '    // ---- ⑥ 逐查询：'
GLOBALS = ('// ---- dbg ----\n#include <cstdio>\n'
           'static int g_dbg_n = 0; static int g_dbg_g = 0; static int g_dbg_lim = %d;\n')


def instrument(core, lim):
    sig = 'template<int DD>\n__aicore__ inline int RadiusCellXStrip('
    i = core.index(sig)
    j = core.index('template<int DD>\n__aicore__ inline int RadiusCellExact(')
    head, body, tail = core[:i], core[i:j], core[j:]
    body = body.replace(sig, (GLOBALS % lim) + sig, 1)
    for old, new in ((PROBE, QRY + PROBE), (ANCHOR6, GRP + ANCHOR6)):
        assert body.count(old) == 1, (old[:40], body.count(old))
        body = body.replace(old, new, 1)
    return head + body + tail


def compose(tag, vec, lim=0):
    shim = io.open(ab.SHIM, encoding='utf-8').read()
    drv = io.open(ab.DRV, encoding='utf-8').read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    if vec:
        core = instrument(core, lim)
    tu = os.path.join(OUTD, '_tudbg_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(['// dbg %s' % tag, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
                           shim, 'using namespace AscendC;',
                           '#define RADIUS_HAVE_VEC 1' if vec else '// A 列', core, drv]))
    exe = os.path.join(OUTD, '_dbg_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败 ' + tag)
    return exe


def parse(raw):
    t = raw.split()
    E = int(t[0])
    v = np.array([int(x) for x in t[1:1 + 2 * E]], dtype=np.int64)
    return v[:E], v[E:]


def truth(c, q, r):
    x = np.asarray(c.x, dtype=np.float64)
    y = np.asarray(c.y, dtype=np.float64)[q]
    d2 = ((x - y) ** 2).sum(axis=1)
    ids = np.nonzero(d2 <= r * r)[0]
    if c.ignore_same:
        ids = ids[ids != q]
    return ids, int(c.k)


def main():
    key, bn, lim = 'k64', 1, 40
    for a in sys.argv[1:]:
        if a.startswith('--bn='):
            bn = int(a[5:])
        elif a.startswith('--nq='):
            lim = int(a[5:])
        else:
            key = a
    name, n, m, d, k, r, dt, ign, same, half = CASES[key]
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
    exA = compose('A', False)
    exB = compose('B', True, lim)
    rA, eA = ab.run(exA, c, os.path.join(OUTD, '_dbgA.txt'), bn)
    rB, eB = ab.run(exB, c, os.path.join(OUTD, '_dbgB.txt'), bn)
    if rA is None or rB is None:
        print('run fail'); print((eA or '')[-300:]); print((eB or '')[-300:]); return 1
    iA, idA = parse(rA)
    iB, idB = parse(rB)
    dA = np.nonzero(iA != iB)[0]
    dB = np.nonzero(idA != idB)[0]
    print('case=%s bn=%d k=%d n=%d m=%d  (r=%g)' % (name, bn, k, n, m, r))
    print('o0 差异槽 %d  首个 %s' % (len(dA), dA[:5]))
    print('o1 差异槽 %d  首个 %s' % (len(dB), dB[:5]))
    gl = {}
    for l in eB.split('\n'):
        if l.startswith('XBG '):
            f = dict(kv.split('=', 1) for kv in l[4:].split())
            gl[int(f['g'])] = f
    print('建表组数 = %d' % len(gl))
    xs = [l for l in eB.split('\n') if l.startswith('XSQ ')]
    print('查询插桩行 = %d' % len(xs))
    gcur = None
    bad = 0
    for l in eB.split('\n'):
        if l.startswith('XBG '):
            f = dict(kv.split('=', 1) for kv in l[4:].split())
            gcur = dict((k, float(v)) for k, v in f.items() if k in ('x0', 'x1', 'invW'))
            continue
        if not l.startswith('XSQ '):
            continue
        head, _, tail = l[4:].partition(':')
        f = dict(kv.split('=', 1) for kv in head.split())
        q = int(f['i'])
        got = [int(t) for t in tail.split()]
        ti, kk = truth(c, q, r)
        want = ti[:kk].tolist()
        if got != want:
            bad += 1
            if bad <= 3 and gcur:
                x0, invW = gcur['x0'], gcur['invW']
                bLo, bHi = int(f['bLo']), int(f['bHi'])
                print('  [!] i=%d qx=%s window=%d..%d L=%s R0=%s wl=%s nh=%s  x0=%.4f invW=%.6f' %
                      (q, f['qx'], bLo, bHi, f['L'], f['R0'], f['wl'], f['nh'], x0, invW))
                x = np.asarray(c.x, dtype=np.float64)
                print('      得 %s' % got[:8])
                print('      真 %s' % want[:8])
                for z in want:
                    t = (x[z][0] - x0) * invW
                    bb = min(15, max(0, int(t)))
                    if bb < bLo or bb > bHi:
                        print('      漏 id=%d x=%g t=%.3f 折到条带 %d（窗口 %d..%d）' %
                              (z, x[z][0], t, bb, bLo, bHi))
                gcur = None
    print('查询级不一致 = %d / %d' % (bad, len(xs)))
    return 0


sys.exit(main())
