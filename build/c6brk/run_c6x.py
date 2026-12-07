# -*- coding: utf-8 -*-
"""v2595-c6gxw 验收探针（bn=40 判题拓扑，AGENTS §9-⑳）。

只做一件事：证明新臂 `RadiusTile4GX` 在 **c6 形状**（n=1960 / k∈{8,16,24,32} / m=15232）
上**真的被跑到 40/40 核**、`Σnq == m`、golden 逐元素 0 mismatch，并且**窗口外一格都不碰**。

判据（预登记，见包内 NOTES.md §预登记判据）：
  ① c6 形状 12 格：子包 `GX` 必须 **40/40** hit=1，`Σ(q1-q0) == m`，golden 0 mismatch；
  ② 父包 `v2571-yub` 同 12 格：golden 0 mismatch（两包都等于 golden ⇒ 互为等价）；
  ③ 窗口外 3 格（n>2048 / k>32 / k<8）：子包 `GX` 必须 **0/40**（证明门有效、不外溢）；
  ④ 探针计数：`ovf == 0`（命中数从不超过 kk ⇒ 截断语义未被破坏）。

用法：python -X utf8 -B build/c6brk/run_c6x.py
"""
import importlib.util
import io
import os
import re
import subprocess
import sys
import zlib

ROOT = r'D:\cann_gcc_2026_mfg'
os.chdir(ROOT)

spec = importlib.util.spec_from_file_location('rs', os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py'))
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)
ab = rs.ab
OUT = os.path.join(ROOT, 'build', 'c6brk', 'out')
os.makedirs(OUT, exist_ok=True)

CHILD = 'v2595-c6gxw'
PARENT = 'v2571-yub'
rs.INJ = list(rs.INJ)
rs.DECL = '#include <cstdio>\n' + rs.DECL

ANCH_GX = '                if (RadiusTile4GX<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
ANCH_T4 = '                if (RadiusTile4Scan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'


def _head(tag, expr):
    return ('{ const int _h = (%s) ? 1 : 0;\n'
            '  fprintf(stderr, "@@A %s hit=%%d bid=%%d q0=%%d q1=%%d n=%%d k=%%d m=%%d aw=-9\\n", '
            '(int)_h,(int)a.bid,(int)a.q0,(int)a.q1,(int)a.n,(int)a.k,(int)a.m); fflush(stderr);\n'
            % (expr, tag))


WRAP_GX = (_head('GX', 'RadiusTile4GX<DD, false>(a, qs0, qs1, a0, b0, a1, b1)') +
           '  if (_h) {\n'
           '    fprintf(stderr, "@@P call=%d q=%d hitq=%d big=%d ovf=%d maxlen=%d dlb=%d\\n", '
           '(int)g_v2595_calls,(int)g_v2595_q,(int)g_v2595_hitq,(int)g_v2595_big,'
           '(int)g_v2595_ovf,(int)g_v2595_maxlen,(int)g_v2595_dlb); fflush(stderr);\n'
           '    return; } }')

WRAP_T4 = _head('T4', 'RadiusTile4Scan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)') + '  if (_h) { return; } }'

RE_A = re.compile(r'@@A (\w+) hit=(-?\d+) bid=(-?\d+) q0=(-?\d+) q1=(-?\d+) n=(\d+) k=(\d+) m=(\d+) aw=(-?\d+)')
RE_P = re.compile(r'@@P call=(-?\d+) q=(-?\d+) hitq=(-?\d+) big=(-?\d+) ovf=(-?\d+) maxlen=(-?\d+) dlb=(-?\d+)')

CASES = []
for k in (8, 16, 24, 32):
    for r, rt in ((0.1, 'sp'), (0.126, 's2'), (2.0, 'dn')):
        CASES.append(('c6-k%-2d-%s' % (k, rt), 1960, 15232, k, r, 0))
OUTWIN = [
    ('out-n4097-k32', 4097, 15232, 32, 0.126, 0),
    ('out-n1025-k64', 1025, 15232, 64, 0.126, 0),
    ('out-k4-n1960', 1960, 15232, 4, 0.126, 0),
]


def build_exe(pkg, tag, probe):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX %s' % old[:40]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    anchors = list(rs.INJ)
    if probe:
        anchors.append((ANCH_GX, WRAP_GX))
    anchors.append((ANCH_T4, WRAP_T4))
    for old, new in anchors:
        assert core.count(old) == 1, '%s/%s 命中 %d: %s' % (pkg, tag, core.count(old), old[:60])
        core = core.replace(old, new)
    parts = ['// 自动生成（build/c6brk/run_c6x.py） pkg=%s' % pkg,
             '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif']
    if probe:
        parts.append('#define V2595_GX_PROBE 1')
    parts += [rs.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
              '#define V2202_SHIM_INLINED 1', rs.SHIMBASE, rs.SHIMTXT,
              'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core,
              rs.RUNTIME, drv + rs.DUMP]
    tu = os.path.join(OUT, '_tu_%s_%s.cpp' % (pkg, tag))
    exe = os.path.join(OUT, '_%s_%s.exe' % (pkg, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        errs = [l for l in ((p.stdout or '') + (p.stderr or '')).split('\n') if 'error:' in l]
        sys.stderr.write('\n'.join(errs[:10]) + '\n')
        raise SystemExit('编译失败 %s' % pkg)
    return exe


def one(exe, name, n, m, k, r, ign):
    case = ab.case_of(name, n, m, 2, k, r, ign=bool(ign), dtype='f32',
                      seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                      nohit=False, same=False, bx=1, by=1, half=400)[1]
    out = os.path.join(OUT, 'c6x_%s.txt' % name)
    raw, err = ab.run(exe, case, out, 40, 0, 1, 0)
    if raw is None:
        return None, ('CRASH ' + (err or '')[-100:])
    ok, msg, det = rs.cmp_gold(raw, case)
    recs = RE_A.findall(err or '')
    route = {}
    for tag, h, bid, q0, q1, rn, rk, rm, aw in recs:
        e = route.setdefault(tag, [0, 0, 0])
        if int(h) == 1:
            e[0] += 1
            e[1] += int(q1) - int(q0)
        else:
            e[2] += 1
    pl = RE_P.findall(err or '')
    probe = pl[-1] if pl else None      # 最后一行 = 全核累计
    return (ok, route, probe, ('' if ok is True else (det or msg)[:44])), ''


def main():
    ec = build_exe(CHILD, 'gx', True)
    ep = build_exe(PARENT, 'par', False)
    print('编译 子/父: OK   (%d 在窗口 + %d 窗口外, bn=40)' % (len(CASES), len(OUTWIN)))
    hdr = ('%-18s %-5s %-16s %-16s %-7s %-6s %-6s %s'
           % ('case', 'gold', '子路由(核/40)', '父路由(核/40)', 'Σnq子', '==m', 'ovf', '备注'))
    print(hdr)
    print('-' * 132)
    bad = 0
    gx_full = 0
    gx_need = 0
    bigs = []
    for name, n, m, k, r, ign in CASES + OUTWIN:
        rc, e1 = one(ec, name, n, m, k, r, ign)
        rp, e2 = one(ep, name, n, m, k, r, ign)
        if rc is None or rp is None:
            bad += 1
            print('%-18s %s' % (name, e1 or e2))
            continue
        okc, routc, probec, detc = rc
        okp, routp, _probe_p, detp = rp
        inwin = name.startswith('c6-')
        note = []
        if okc is not True:
            bad += 1
            note.append('子:' + detc)
        if okp is not True:
            bad += 1
            note.append('父:' + detp)

        def fmt(route):
            if not route:
                return '-'
            return ' '.join('%s:%d' % (t, e[0]) for t, e in sorted(route.items()) if e[0] or e[2])

        gxn = routc.get('GX', [0])[0]
        sumnq = routc.get('GX', [0, 0])[1]
        ovf = int(probec[4]) if probec else -1
        if inwin:
            gx_need += 1
            if gxn == 40:
                gx_full += 1
            else:
                bad += 1
                note.append('GX 未满 40!')
            if sumnq != m:
                bad += 1
                note.append('Σnq=%d' % sumnq)
            if ovf != 0:
                bad += 1
                note.append('ovf<0 或 >0!')
            if probec:
                bigs.append((name, int(probec[2]), int(probec[3])))
        else:
            if gxn != 0:
                bad += 1
                note.append('窗口外被 GX 接管!')
            if sumnq != -1 and sumnq != 0:
                bad += 1
                note.append('窗口外 Σnq=%d' % sumnq)
        print('%-18s %-5s %-16s %-16s %-7d %-6s %-6d %s' % (
            name, 'OK' if (okc is True and okp is True) else 'BAD',
            fmt(routc), fmt(routp), sumnq,
            'OK' if (not inwin or sumnq == m) else 'NO', ovf, ' '.join(note)))
    print('-' * 132)
    if bigs:
        print('探针（最后一行 = 全核累计）：')
        for nm, hitq, big in bigs:
            print('  %-18s 命中查询数=%-7d 慢路(>32)=%d' % (nm, hitq, big))
    print('c6 窗口 12 格: GX 40/40 于 %d/%d' % (gx_full, gx_need))
    print('RESULT: %s' % ('PASS' if bad == 0 and gx_full == gx_need and gx_need > 0 else 'FAIL(%d)' % bad))
    return 0 if (bad == 0 and gx_full == gx_need and gx_need > 0) else 1


if __name__ == '__main__':
    sys.exit(main())
