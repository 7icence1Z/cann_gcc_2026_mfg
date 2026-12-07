# -*- coding: utf-8 -*-
# [c5t2_probe] 只给 v2554-c5t2 用：c5 形状上「T=2 合并」到底触发几次、语义对不对。
# 只改内存里的 TU 文本，`ops/radius/**` 一个字节不动。
#   python -X utf8 -B build/c5t2_probe.py v2554-c5t2
import io
import os
import sys
import zlib
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab

_argv = sys.argv[1:]
PKG = ([a for a in _argv if not a.startswith('-')] or ['v2554-c5t2'])[0]
ONLY = ''
CAP = '--cap2048' in _argv
CAPV = next((int(a.split('=')[1]) for a in _argv if a.startswith('--cap=')), 0)
MUT = '--mut1' in _argv      # 变异自证：把 B 的 Adds 落点改回 [0,al)（只写前 used 条）   # 只在内存里把 flush 阈值 4096 -> 2048，用来让合并分支真的进一次
for _a in _argv:
    if _a.startswith('--only='):
        ONLY = _a.split('=', 1)[1]

DECLX = RS.DECL + (
    'static long long g_t2_call = 0;\n'
    'static long long g_t2_used = 0;\n'
    'static long long g_t2_last = 0;\n'
    'static long long g_t2_big = 0;      // al > 2048（2*al > 4096）\n'
    'static long long g_t2_pair = 0;     // 合并分支真进\n'
    'static long long g_t2_slot = 0;\n'
    'static long long g_t2_su[8192]; static long long g_t2_sl[8192]; static long long g_t2_sn[8192];\n'
    'static long long g_t2_iter=0, g_t2_skip=0, g_t2_c1=0, g_t2_c2=0, g_t2_c3=0;\n'
)

DUMPX = (
    '\nnamespace { struct C5T2Dump { ~C5T2Dump() {\n'
    '    fprintf(stderr, "T2 call=%lld usedsum=%lld last=%lld big=%lld pair=%lld\\n",\n'
    '        g_t2_call, g_t2_used, g_t2_last, g_t2_big, g_t2_pair);\n'
    '    fprintf(stderr, "T2b iter=%lld skip=%lld c1=%lld c2=%lld c3=%lld\\n",\n'
    '        g_t2_iter, g_t2_skip, g_t2_c1, g_t2_c2, g_t2_c3);\n'
    '    long long ns = g_t2_slot < 8192 ? g_t2_slot : 8192;\n'
    '    for (long long i = 0; i < ns; ++i) {\n'
    '        fprintf(stderr, "U used=%lld last=%lld nq=%lld\\n", g_t2_su[i], g_t2_sl[i], g_t2_sn[i]); }\n'
    '} } g_t2_dump; }\n'
)

INJX = [
    ('    const int al = (used+63)&~63;\n    int pending = 0;',
     '    const int al = (used+63)&~63;\n'
     '    { long long _s = __atomic_fetch_add(&g_t2_slot, 1LL, __ATOMIC_RELAXED);\n'
     '      __atomic_fetch_add(&g_t2_call, 1LL, __ATOMIC_RELAXED);\n'
     '      __atomic_fetch_add(&g_t2_used, (long long)used, __ATOMIC_RELAXED);\n'
     '      if (isLast) { __atomic_fetch_add(&g_t2_last, 1LL, __ATOMIC_RELAXED); }\n'
     '      if (2*al > 4096) { __atomic_fetch_add(&g_t2_big, 1LL, __ATOMIC_RELAXED); }\n'
     '      if (_s >= 0 && _s < 8192) { g_t2_su[_s] = (long long)used; g_t2_sl[_s] = isLast ? 1 : 0; g_t2_sn[_s] = (long long)nq; } }\n'
     '    int pending = 0;', 1),
    ('if (2*al <= 4096 && qq+1 < rem && u.counts.GetValue(q+1) != a.k) {',
     'if (2*al<=4096) ++g_t2_c1;\n'
     '                if (2*al<=4096 && qq+1<rem) ++g_t2_c2;\n'
     '                if (2*al<=4096 && qq+1<rem && u.counts.GetValue(q+1)!=a.k) ++g_t2_c3;\n'
     '                if (2*al <= 4096 && qq+1 < rem && u.counts.GetValue(q+1) != a.k) { '
     '__atomic_fetch_add(&g_t2_pair, 1LL, __ATOMIC_RELAXED);', 1),
    ('        while (qq < rem) {\n            const int q = q0 + qq;',
     '        while (qq < rem) { ++g_t2_iter;\n            const int q = q0 + qq;', 1),
    ('            if (count == a.k) { ++qq; continue; }',
     '            if (count == a.k) { ++g_t2_skip; ++qq; continue; }', 1),
]


def build_exe(pkg):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in RS.INJ:
        n = core.count(old)
        assert n == 1, 'RS.INJ 锚点 %d 次: %s' % (n, old[:70])
        core = core.replace(old, new)
    if CAPV:
        old = 'used+need>u.capacity'
        assert core.count(old) == 1, 'CAP 锚点 %d' % core.count(old)
        core = core.replace(old, 'used+need>%d' % (CAPV or 2048))
    if MUT:
        # 变异：把 B 的平方项落点从 [al,2al) 改回 [0,al)（= 只写前 used 条），语义必错。
        old = 'Adds(u.dist[al], u.packed(0), -u.ys.GetValue(qb), al);'
        assert core.count(old) == 1, 'MUT 锚点 %d' % core.count(old)
        core = core.replace(old, 'Adds(u.dist, u.packed(0), -u.ys.GetValue(qb), al);')
    for old, new, want in INJX:
        n = core.count(old)
        assert n == want, '%s: 锚点 %d 次（期望 %d）: %s' % (pkg, n, want, old[:70])
        core = core.replace(old, new)
    parts = [
        '// auto (build/c5t2_probe.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECLX, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', RS.SHIMBASE, RS.SHIMTXT,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + DUMPX,
    ]
    tu = os.path.join(RS.OUTD, '_tu_c5t2_%s.cpp' % pkg)
    exe = os.path.join(RS.OUTD, '_c5t2_%s.exe' % pkg)
    os.makedirs(RS.OUTD, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    r = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', tu, '-o', exe],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode != 0:
        sys.stderr.write(r.stderr[-6000:])
        raise SystemExit('compile failed: %s' % pkg)
    print('[build] %s  (%d B)' % (exe, os.path.getsize(exe)))
    return exe


CASES = [
    ('c5-n57344-m1515-r6', 57344, 1515, 3, 64, 6.0, 'f16', 400),
    ('c5-n61440-m1515-r42', 61440, 1515, 3, 64, 42.0, 'f16', 400),
]


def main():
    exe = build_exe(PKG)
    print('PKG = %s' % PKG)
    for (nm, n, m, d, k, r, dt, hf) in CASES:
        if ONLY and ONLY not in nm:
            continue
        _nm, c = ab.case_of(nm, n, m, d, k, r, ign=False, dtype=dt,
                            seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7, same=False, half=hf)
        out = os.path.join(RS.OUTD, '_c5t2_out_%d.bin' % os.getpid())
        raw, err = ab.run(exe, c, out, 40)
        if raw is None:
            print('%-28s CRASH  %s' % (nm, (err or '')[-800:].replace('\n', ' | ')))
            continue
        _r = RS.cmp_gold(raw, c)
        verdict = _r[1] + (('  |  ' + _r[2]) if len(_r) > 2 and _r[2] else '')
        d2 = {'U': []}
        for ln in (err or '').split('\n'):
            ln = ln.strip()
            if not ln:
                continue
            tag, rest = ln.split(' ', 1) if ' ' in ln else (ln, '')
            kv = {}
            for it in rest.split():
                if '=' in it:
                    a, b = it.split('=', 1)
                    try:
                        kv[a] = int(b)
                    except ValueError:
                        kv[a] = b
            if tag == 'T2':
                d2['U'] = [kv]
        tot = d2['U'][0] if d2['U'] else {}
        us = []
        for ln in (err or '').split('\n'):
            ln = ln.strip()
            if ln.startswith('U '):
                kv = dict(x.split('=', 1) for x in ln[2:].split() if '=' in x)
                us.append((int(kv['used']), int(kv['last']), int(kv.get('nq', -1))))
        pads = sum(1 for t in us if t[0] > 2048)
        print('%-28s %s' % (nm, verdict))
        print('   [Exact 入口] 次数=%s  Σused=%s  末次(isLast)=%s  used>2048=%s  合并分支=%s'
              % (tot.get('call', -1), tot.get('usedsum', -1), tot.get('last', -1),
                 tot.get('big', -1), tot.get('pair', -1)))
        for ln in (err or '').split('\n'):
            if ln.strip().startswith('T2b '):
                print('   [门分解] ' + ln.strip())
        for (u, l, nq) in us:
            if ((u+63)&~63)*2 <= 4096:
                print('   [窄调用] used=%d al2=%d nq=%d isLast=%d' % (u, ((u+63)&~63)*2, nq, l))
        for (u, l, nq) in us:
            if l:
                print('   [末次 used] %d  ->  2*al=%d  %s' % (u, ((u+63)&~63)*2, '合并可进' if ((u+63)&~63)*2 <= 4096 else '合并进不去'))
        if us:
            vs = sorted(t[0] for t in us)
            print('   [used] n=%d min=%d p50=%d max=%d  >2048: %d/%d'
                  % (len(us), vs[0], vs[len(vs)//2], vs[-1], pads, len(us)))


if __name__ == '__main__':
    main()
