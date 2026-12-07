# -*- coding: utf-8 -*-
"""v1780 x-strip 机制实测（本地 CPU 语义桩）：插桩计数 + 平均 al 降幅核算。

不改包、不改冻结脚本：把包内核的 [CORE] 段读出来、在内存里插桩、拼 TU、编译、跑
`build/_suite_cells.py` 的 8 个 cells 用例（bn=40 判题拓扑），再解析 stderr 的 XSM 行。

用法: python -B build/v1780_xstrip/xsmeasure.py [--bn=40]
"""
import importlib.util, io, os, re, subprocess, sys, zlib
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
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case.txt')

CASES = [  # 与 build/_suite_cells.py 完全一致
    ('cells-c4like-k64',     20000,  6000, 2,  64, 6.0, 'f32', False, False, 400),
    ('cells-c4like-dense64', 20000,  6000, 2,  64, 2.0, 'f32', False, False, 4),
    ('cells-c4like-k8',      16384,  6144, 2,   8, 6.0, 'f32', False, False, 400),
    ('cells-c4like-k128',    24576,  6144, 2, 128, 6.0, 'f32', False, False, 400),
    ('cells-c4like-d3-k32',  20000,  6000, 3,  32, 6.0, 'f32', False, False, 400),
    ('cells-c5like-f16-k64', 61440,  5100, 3,  64, 6.0, 'f16', False, False, 400),
    ('cells-c5like-f16-d2',  61440,  5100, 2,  32, 6.0, 'f16', False, False, 400),
    ('cells-ign-k16',        20000, 20000, 2,  16, 6.0, 'f32', True,  True,  400),
]

# 判题密度档（`build/v1720_sparse_gate.py` 的 c4 两例原样搬入：均匀撒点 + 精确 r ⇒ h≈37）
JUDGE = [
    ('c4-sparse-h37-k64',  2, 'f32', 20480, 6000, 64, 2.0, False, 82.70, False),
    ('c4-sparse-ign-k64',  2, 'f32', 20480, 6000, 64, 2.0, True,  82.70, True),
]


def judge_case(name, d, dtype, n, m, k, r, ign, side, copy_half):
    import numpy as np
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 17
    rng = np.random.default_rng(seed)
    gx = (rng.random((n, d)) * side).astype(np.float32)
    gy = (rng.random((m, d)) * side).astype(np.float32)
    if copy_half:
        lim = min(n, m)
        gy[0:lim:2] = gx[0:lim:2]
    return ab.REF._mk_case(gx, gy, r, k, [0, n], [0, m], ignore_same=ign, dtype=dtype)

GLOBALS = r'''
// ---------- [measure] 插桩（只在本地桩 TU 里，不进提交面）----------
#include <cstdio>
struct XsRec { long long q0; int nq; int used; int al; int ok; int err;
               int wAlSum; int wlenSum; int nhSum; int qd; int qfb;
               int zh; int tile; int sc; int gapSum; };
static XsRec g_xsr[8192];
static int g_xsn = 0;
__attribute__((destructor)) static void xs_dump(void) {
    for (int k = 0; k < g_xsn; ++k) {
        const XsRec &r = g_xsr[k];
        std::fprintf(stderr,
            "XSM q0=%lld nq=%d used=%d al=%d ok=%d err=%d wAl=%d wlen=%d nh=%d qd=%d qfb=%d "
            "zh=%d tile=%d sc=%d gap=%d\n",
            r.q0, r.nq, r.used, r.al, r.ok, r.err, r.wAlSum, r.wlenSum, r.nhSum, r.qd, r.qfb,
            r.zh, r.tile, r.sc, r.gapSum);
    }
}
'''


def instrument(core):
    sig = 'template<int DD>\n__aicore__ inline int RadiusCellXStrip('
    i = core.index(sig)
    j = core.index('template<int DD>\n__aicore__ inline int RadiusCellExact(')
    head, body, tail = core[:i], core[i:j], core[j:]
    body = body.replace(sig, GLOBALS + '\n' + sig, 1)
    init = ('    XsRec &R = g_xsr[(g_xsn < 8192) ? g_xsn++ : 8191];\n'
            '    R.q0 = a.q0; R.nq = nq; R.used = used; R.al = (used + 63) & ~63;\n'
            '    R.ok = 0; R.err = 0; R.wAlSum = 0; R.wlenSum = 0; R.nhSum = 0; R.qd = 0;\n'
            '    R.qfb = 0; R.zh = 0; R.tile = 0; R.sc = 0; R.gapSum = 0;\n')
    a = 'int first, int nq, int used, float bx0, float bx1) {\n'
    assert body.count(a) == 1
    body = body.replace(a, a + init)

    def ins(anchor, text):
        nonlocal body
        assert body.count(anchor) == 1, (anchor, body.count(anchor))
        body = body.replace(anchor, text + anchor)

    ins('                // 窗口内无候选 ⇒ 零命中', '                ++R.zh;\n')
    ins('            const int nhh = (int)nh;',
        '            R.nhSum += (int)nh; R.wAlSum += (wlen + 63) & ~63; R.wlenSum += wlen; ++R.qd;\n')
    ins('                RadiusCellQueryOld<DD>(a, u, epoch, first, used, al, true, canTile, kk, qq, q,',
        '                ++R.qfb;\n')
    ins('                __gm__ int64_t *p0 = &a.o0[i * a.k];', '                ++R.tile;\n')
    ins('            for (int j = 0; j < hv && count < kk; ++j) {', '            if (hv > 0) { ++R.sc; }\n')
    ins('            sxA.SetValue((uint32_t)j, 1.0e30f);', '            ++R.gapSum;\n')
    # 所有失败返回都带行号
    body = body.replace('{ return -1; }', '{ R.err = __LINE__ % 10000; return -1; }')
    body = body.replace('    return pending;\n}\n', '    R.ok = 1;\n    return pending;\n}\n')
    assert 'R.ok = 1;' in body
    return head + body + tail


def compose(tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = instrument(ab.SIM.extract_core(KERNEL))
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(['// measure %s' % tag, ab.SIM.PRELUDE, ab.SIM.HELPER,
                           ab.SIM.HALF_REF, shim, 'using namespace AscendC;',
                           '#define RADIUS_HAVE_VEC 1', core, drv]))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('compile fail %s' % tag)
    return exe


RE = re.compile(r'XSM q0=(-?\d+) nq=(\d+) used=(\d+) al=(\d+) ok=(\d+) err=(\d+) '
                r'wAl=(\d+) wlen=(\d+) nh=(\d+) qd=(\d+) qfb=(\d+) zh=(\d+) tile=(\d+) sc=(\d+) gap=(\d+)')


def parse(stderr):
    out = []
    for m in RE.finditer(stderr or ''):
        g = m.groups()
        out.append(dict(q0=int(g[0]), nq=int(g[1]), used=int(g[2]), al=int(g[3]), ok=int(g[4]),
                        err=int(g[5]), wAl=int(g[6]), wlen=int(g[7]), nh=int(g[8]), qd=int(g[9]),
                        qfb=int(g[10]), zh=int(g[11]), tile=int(g[12]), sc=int(g[13]), gap=int(g[14])))
    return out


def main():
    bn = 40
    for a in sys.argv[1:]:
        if a.startswith('--bn='):
            bn = int(a.split('=')[1])
    exe = compose('instr')
    print('== v1780 x-strip 实测（本地 CPU 语义桩）  pkg=%s  bn=%d ==' % (PKG, bn))
    print('   %-22s %4s %5s %5s %6s %6s %6s %6s %6s %5s %5s %5s %5s'
          % ('case', 'm', 'ent', 'okC', 'Sused', 'Sal*q', 'SwAl', 'dwn%', 'muWlen', 'nh', 'qfb', 'zh', 'tile'))
    tot = dict(used=0, oldAl=0, newAl=0, nq=0, wlen=0, nh=0, qfb=0, zh=0, tile=0, sc=0, gap=0, ent=0, okc=0)
    rows = []
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        rows.append((name, m, lambda nn=name, a=n, b=m, c=d, e=k, f=r, g=ign, h=dt, s=seed, t=same,
                     u=half: ab.case_of(nn, a, b, c, e, f, ign=g, dtype=h, seed=s, same=t, half=u)))
    for (name, d, dt, n, m, k, r, ign, side, ch) in JUDGE:
        rows.append((name, m, lambda nn=name, a=d, b=dt, c=n, e=m, f=k, g=r, h=ign, i=side, j=ch:
                     ('', judge_case(nn, a, b, c, e, f, g, h, i, j))))
    for (name, m, mk) in rows:
        _nm, c = mk()
        o = os.path.join(OUTD, '%s.%s.txt' % (PKG, name))
        rA, eA = ab.run(exe, c, o, bn)
        if rA is None:
            print('  %-22s 运行失败 %s' % (name, eA))
            continue
        rec = parse(eA)
        if not rec:
            print('  %-22s 无 XSM 记录（分支未进入）' % name)
            continue
        okc = sum(1 for x in rec if x['ok'])
        sused = sum(x['used'] for x in rec)
        sAlq = sum(x['al'] * x['nq'] for x in rec)          # 原路：每查询扫 al 个候选
        sWAl = sum(x['wAl'] for x in rec)                   # 新路：每查询扫 wAl 个
        nq = sum(x['nq'] for x in rec)
        qd = sum(x['qd'] for x in rec)
        wlen = sum(x['wlen'] for x in rec)
        nh = sum(x['nh'] for x in rec)
        red = 100.0 * (1.0 - sWAl / sAlq) if sAlq else 0.0
        print('   %-22s %4d %5d %5d %6d %6d %6d %6.1f %6.1f %5d %5d %5d %5d'
              % (name, m, len(rec), okc, sused, sAlq, sWAl, red,
                 (wlen / qd if qd else 0), nh, sum(x['qfb'] for x in rec),
                 sum(x['zh'] for x in rec), sum(x['tile'] for x in rec)))
        # Σnq == m 校验（每个核的每个组都进分支才成立）
        print('       Sigma nq = %d  / m = %d  %s | qdone=%d | sc=%d | gap=%d | err=%s'
              % (nq, m, 'OK' if nq == m else 'MISMATCH',
                 qd, sum(x['sc'] for x in rec), sum(x['gap'] for x in rec),
                 sorted(set(x['err'] for x in rec if not x['ok'])) or '-'))
        for key in ('used', 'oldAl', 'newAl', 'nq', 'wlen', 'nh', 'qfb', 'zh', 'tile', 'sc', 'gap'):
            pass
        tot['used'] += sused
        tot['oldAl'] += sAlq
        tot['newAl'] += sWAl
        tot['nq'] += nq
        tot['wlen'] += wlen
        tot['nh'] += nh
        tot['qfb'] += sum(x['qfb'] for x in rec)
        tot['zh'] += sum(x['zh'] for x in rec)
        tot['tile'] += sum(x['tile'] for x in rec)
        tot['sc'] += sum(x['sc'] for x in rec)
        tot['gap'] += sum(x['gap'] for x in rec)
        tot['ent'] += len(rec)
        tot['okc'] += okc
    print('')
    if tot['oldAl']:
        print('TOTAL  entries=%d  ok=%d  Sigma used=%d  Sigma al*nq=%d  Sigma wAl=%d  '
              '平均降幅=%.2f%%' % (tot['ent'], tot['okc'], tot['used'], tot['oldAl'],
                                   tot['newAl'], 100.0 * (1.0 - tot['newAl'] / tot['oldAl'])))
        print('       每查询平均：al=%.1f -> wAl=%.1f（wlen=%.1f）nh=%.2f  zh=%d  qfb=%d  '
              'tile=%d  sc=%d  gap=%d'
              % (tot['oldAl'] / tot['nq'], tot['newAl'] / tot['nq'], tot['wlen'] / tot['nq'],
                 tot['nh'] / tot['nq'], tot['zh'], tot['qfb'], tot['tile'], tot['sc'], tot['gap']))
    return 0


sys.exit(main())
