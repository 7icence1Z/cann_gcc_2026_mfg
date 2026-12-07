# -*- coding: utf-8 -*-
"""[v1971-cells-t2] 判题拓扑 `bn=40` 下的机制执行计数 + 向量 op 计数 A/B。

三件事，本地桩能做的全做：

1. **执行计数**：把 `T2HDR`（`used/al/nq/Tb/canB/qb/kk/DD`）打进 kernel 副本，
   跑判题拓扑 ⇒ 每核 `canB`（= 本机制的 `ok`）+ `Σnq == m`。
2. **op 计数 A/B**：同一份树，`canB` 恒假的副本 vs 真包，比 `STAT vec=`（`g_n_vec` 向量指令
   调用次数，判题拓扑、同一用例）⇒ **机制到底省了多少条向量发射**（本机只能给条数，不能给 µs）。
3. **等价性**：`canB` 恒假 == `v1961` 父包逐字节（证明尾路就是父包），且真包 == 父包。

用法：python -X utf8 -B build/v1971_t2/cnt.py [bn]
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
PKG = 'v1971-cells-t2'
PAR = 'v1961-c4-novs'
KER_NEW = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
KER_PAR = os.path.join(ROOT, 'ops', 'radius', PAR, 'op_kernel', 'radius.cpp')
BN = int([a for a in sys.argv[1:] if a.isdigit()][0]) if any(a.isdigit() for a in sys.argv[1:]) else 40

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, '_pc')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

OFF_LINE = 'const bool canB = false;'
HDR = ('    fprintf(stderr, "T2HDR used=%d al=%d nq=%d Tb=%d canB=%d qb=%d k=(%d) DD=%d ign=%d\\n",\n'
       '            used, al, nq, Tb, (int)canB, qb, (int)a.k, (int)DD, (int)a.ignSame);\n')

# name, n, m, d, k, r, dtype, ign, same, half
CASES = [
    ('c4-n16384-m6144-d2-k8',   16384, 6144, 2, 8,  6.0, 'f32', True,  False, 400),
    ('c4-n16384-m6144-d2-k16',  16384, 6144, 2, 16, 6.0, 'f32', True,  False, 400),
    ('c4-n16384-m6144-d2-k32',  16384, 6144, 2, 32, 6.0, 'f32', True,  False, 400),
    ('c4-n20480-m12288-d2-k16', 20480, 12288, 2, 16, 6.0, 'f32', True, False, 400),
    ('c5-f16-d3-n61440-m5100',  61440, 5100, 3, 32, 6.0, 'f16', False, False, 400),
    ('dense-d2-n16384-m6144',   16384, 6144, 2, 32, 2.0, 'f32', True,  False, 4),
    ('ign-d2-n16384-m16384-k16', 16384, 16384, 2, 16, 6.0, 'f32', True, True, 400),
]


def arm(core_src, tag, hdr=False):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    parts = [
        '// 自动生成，勿手改（build/v1971_t2/cnt.py）  %s  %s  bn=%d' % (PKG, tag, BN),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core_src, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    print('  编译 OK: %s.exe' % tag)
    return exe


def stats(err):
    d = ab.parse_stat(err)
    for ln in err.split('\n'):
        for pre in ('ST2 ', 'T2HDR '):
            if ln.startswith(pre):
                tgt = d
                if pre == 'T2HDR ':
                    tgt = d.setdefault('_hdr', [])
                    tgt.append(ln[len(pre):].strip())
                    continue
                for it in ln[len(pre):].split():
                    if '=' in it:
                        k, v = it.split('=', 1)
                        try:
                            d['s_' + k] = int(v)
                        except ValueError:
                            d['s_' + k] = v
    return d


def main():
    print('== %s · 判题拓扑 bn=%d · 机制执行计数 + 向量 op 计数 A/B ==' % (PKG, BN))
    with io.open(KER_NEW, encoding='utf-8', newline='') as f:
        new = f.read()
    assert '\r\n' not in new
    ln = new.split('\n')
    # ① canB 恒假（= 父包尾路），供 op 计数与等价性
    off = []
    hit = 0
    for l in ln:
        if l.strip().startswith('const bool canB ='):
            off.append('    ' + OFF_LINE)
            hit += 1
        else:
            off.append(l)
    assert hit == 1, hit
    # ② 真包 + T2HDR
    on = []
    hit = 0
    for l in ln:
        on.append(l)
        if l.strip().startswith('const int tt = Tb * al;'):
            on.append(HDR.rstrip('\n'))
            hit += 1
    assert hit == 1, hit
    def core_from_text(txt, tag):
        pth = os.path.join(OUTD, '_ker_%s.cpp' % tag)
        with io.open(pth, 'w', encoding='utf-8', newline='\n') as f:
            f.write(txt)
        return ab.SIM.extract_core(pth)

    coreOff = core_from_text('\n'.join(off), 'off')
    coreOn = core_from_text('\n'.join(on), 'on')
    corePar = ab.SIM.extract_core(KER_PAR)
    exOff = arm(coreOff, 'OFF')
    exOn = arm(coreOn, 'ON')
    exPar = arm(corePar, 'PAR')
    print('')
    bad = 0
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        p = {}
        for tag, exe in (('OFF', exOff), ('ON', exOn), ('PAR', exPar)):
            o = os.path.join(OUTD, '%s.%d.%s.txt' % (name, BN, tag))
            raw, err = ab.run(exe, c, o, BN)
            p[tag] = (raw, stats(err))
        okOffPar = p['OFF'][0] is not None and p['OFF'][0] == p['PAR'][0]
        okOnPar = p['ON'][0] is not None and p['ON'][0] == p['PAR'][0]
        if not (okOffPar and okOnPar):
            bad += 1
        dOff, dOn = p['OFF'][1], p['ON'][1]
        vec = (dOff.get('vec'), dOn.get('vec'))
        cmp_ = (dOff.get('s_cmp'), dOn.get('s_cmp'))
        gmsk = (dOff.get('s_gmsk'), dOn.get('s_gmsk'))
        bar = (dOff.get('s_bar'), dOn.get('s_bar'))
        getv = (dOff.get('get'), dOn.get('get'))
        ratio = ('%.3f' % (vec[0] / float(vec[1]))) if (vec[0] and vec[1]) else 'n/a'
        hdr = dOn.get('_hdr') or []
        canb = [h for h in hdr if 'canB=1' in h]
        useds = sorted({int(h.split('used=')[1].split()[0]) for h in hdr})
        als = sorted({int(h.split('al=')[1].split()[0]) for h in hdr})
        nqs = [int(h.split('nq=')[1].split()[0]) for h in hdr]
        print('  %-26s OFF==PAR:%-5s ON==PAR:%-5s' % (name, okOffPar, okOnPar))
        print('      vec  OFF %-8s ON %-8s 倍率 %s   (cmp %s->%s gmsk %s->%s bar %s->%s get %s->%s)'
              % (vec[0], vec[1], ratio, cmp_[0], cmp_[1], gmsk[0], gmsk[1], bar[0], bar[1],
                 getv[0], getv[1]))
        print('      调用 %d 次 / canB=1 的 %d 次 / used%s / al%s / Σnq=%d (m=%d) %s'
              % (len(hdr), len(canb), useds if len(useds) <= 8 else '(%d 种)' % len(useds),
                 als if len(als) <= 8 else '(%d 种)' % len(als), sum(nqs), m,
                 'OK' if sum(nqs) == m else '**不等于 m**'))
        if canb:
            h = canb[0]
            print('        样例行: %s' % h)
    print('')
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL(%d)' % bad))
    return 0 if bad == 0 else 1


sys.exit(main())
