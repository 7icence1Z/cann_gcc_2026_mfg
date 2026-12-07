# -*- coding: utf-8 -*-
"""[v1977-cells-t2-d3] 判题拓扑 `bn=40` 下的机制执行计数 + 向量 op 计数 A/B（轻量版）。

三件事，本地桩能做的全做（**只给条数，不给 µs**）：

1. **执行计数**：把 `T2HDR`（`used/al/nq/Tb/canB/qb/kk/DD/ign`）打进 kernel 副本，跑判题拓扑
   ⇒ 每核 `canB`（= 本机制的 `ok`）+ `Σnq == m` 校验。
2. **op 计数 A/B**：同一份树，`canB` 恒假的副本 vs 真包 vs 父包 `v1971-cells-t2`，
   比 `STAT vec=`（`g_n_vec` 向量指令**调用次数**）⇒ 机制到底省了多少条向量发射。
3. **等价性**：`canB` 恒假 == `v1977` 尾路；`v1977`（真包）与 `v1971`（父包）逐字节同输出。

用法：python -X utf8 -B build/v1977_c5/test_v1977.py [bn]
      (exe 有缓存：源码/参数不变就不重编，第二次起 ≈2 s)
"""
import importlib.util
import io
import os
import subprocess
import sys
import time
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
PKG = 'v1977-cells-t2-d3'
PAR = 'v1971-cells-t2'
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
    ('c4-n16384-m6144-d2-k16',   16384,  6144, 2, 16, 6.0, 'f32', True,  False, 400),
    ('c4-n16384-m6144-d2-k32',   16384,  6144, 2, 32, 6.0, 'f32', True,  False, 400),
    ('c4-n20480-m12288-d2-k16',  20480, 12288, 2, 16, 6.0, 'f32', True,  False, 400),
    ('c5-f16-d3-n61440-m5100',   61440,  5100, 3, 64, 6.0, 'f16', False, False, 400),
    ('c5-f32-d3-n20480-m6000',   20480,  6000, 3, 32, 6.0, 'f32', False, False, 400),
    ('d3-f16-ign-k64',           61440,  5100, 3, 64, 6.0, 'f16', True,  False, 400),
    ('ign-d2-n16384-m16384-k16', 16384, 16384, 2, 16, 6.0, 'f32', True,  True,  400),
    ('dense-d2-n16384-m6144',    16384,  6144, 2, 32, 2.0, 'f32', True,  False, 4),
]


def arm(core_src, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    parts = [
        '// 自动生成，勿手改（build/v1977_c5/test_v1977.py）  %s  %s  bn=%d' % (PKG, tag, BN),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core_src, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    body = '\n'.join(parts)
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    stamp = os.path.join(OUTD, '_%s.stamp' % tag)
    sig = '%d|%s' % (len(body.encode('utf-8')), zlib.crc32(body.encode('utf-8')))
    if os.path.isfile(exe) and os.path.isfile(stamp):
        with io.open(stamp, encoding='utf-8') as f:
            if f.read().strip() == sig:
                return exe
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write(body)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    with io.open(stamp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(sig + '\n')
    print('  编译 OK: %s.exe' % tag)
    return exe


def stats(err):
    d = ab.parse_stat(err)
    for ln in err.split('\n'):
        if ln.startswith('ST2 '):
            for it in ln[4:].split():
                if '=' in it:
                    k, v = it.split('=', 1)
                    try:
                        d['s_' + k] = int(v)
                    except ValueError:
                        d['s_' + k] = v
        elif ln.startswith('T2HDR '):
            d.setdefault('_hdr', []).append(ln[len('T2HDR '):].strip())
    return d


def field(h, key):
    return int(h.split(key + '=')[1].split()[0])


def main():
    t0 = time.time()
    print('== %s · 判题拓扑 bn=%d · 机制执行计数 + 向量 op 计数 A/B ==' % (PKG, BN))
    with io.open(KER_NEW, encoding='utf-8', newline='') as f:
        new = f.read()
    assert '\r\n' not in new
    ln = new.split('\n')
    off, on, hit = [], [], 0
    for l in ln:
        if l.strip().startswith('const bool canB ='):
            off.append('    ' + OFF_LINE)
            hit += 1
        else:
            off.append(l)
    assert hit == 1, hit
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

    exOff = arm(core_from_text('\n'.join(off), 'off'), 'v1977_OFF')
    exOn = arm(core_from_text('\n'.join(on), 'on'), 'v1977_ON')
    exPar = arm(ab.SIM.extract_core(KER_PAR), 'v1971_PAR')
    print('')
    bad = 0
    totOff = totOn = totPar = 0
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
        okOnOff = p['ON'][0] is not None and p['ON'][0] == p['OFF'][0]
        if not (okOffPar and okOnPar and okOnOff):
            bad += 1
        vecOff, vecOn = p['OFF'][1].get('vec', 0), p['ON'][1].get('vec', 0)
        vecPar = p['PAR'][1].get('vec', 0)
        totOff += vecOff
        totOn += vecOn
        totPar += vecPar
        hdr = p['ON'][1].get('_hdr') or []
        canb = [h for h in hdr if 'canB=1' in h]
        dds = sorted({field(h, 'DD') for h in canb})
        tbs = sorted({field(h, 'Tb') for h in canb})
        als = sorted({field(h, 'al') for h in canb})
        nqs = [field(h, 'nq') for h in hdr]
        ratio = ('%.3f' % (vecPar / float(vecOn))) if vecOn else 'n/a'
        ratioOff = ('%.3f' % (vecOff / float(vecOn))) if vecOn else 'n/a'
        print('  %-26s OFF==PAR:%-3s ON==PAR:%-3s ON==OFF:%-3s' % (name, okOffPar, okOnPar, okOnOff))
        print('      vec  v1971 %-7d v1977-OFF %-7d v1977-ON %-7d  ON/父=%s  OFF/ON=%s'
              % (vecPar, vecOff, vecOn, ratio, ratioOff))
        print('      调用 %d 次 / canB=1 的 %d 次 / Tb%s al%s DD%s / Σnq=%d (m=%d) %s'
              % (len(hdr), len(canb), tbs, als if len(als) <= 6 else '(%d 种)' % len(als),
                 dds, sum(nqs), m, 'OK' if sum(nqs) == m else '**不等于 m**'))
    print('')
    print('  合计 vec：v1971 %d  v1977-OFF %d  v1977-ON %d   ⇒ 父/新 = %.3f，OFF/ON = %.3f'
          % (totPar, totOff, totOn, totPar / float(totOn), totOff / float(totOn)))
    print('  耗时 %.1f s' % (time.time() - t0))
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL(%d)' % bad))
    return 0 if bad == 0 else 1


sys.exit(main())
