# -*- coding: utf-8 -*-
"""v2228 问题 1 定性探针 v3：c6 形状在 `RadiusGlobalCSR` 里**选中了哪套配置**
（`G` 网格、`C=cp` 格容量、`hInO1`、`qInO0`=查询平面拆分 `qs`、`kScal`、`stB` 垫存区字节数），
以及 40 核是否一致。临时包，跑完即删。"""
import importlib.util
import io
import os
import shutil
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2224-c6-break')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2228-probe-tmp')
LOG = os.path.join(ROOT, 'build', 'v2228_csr', '_probe3.log')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

HEAD = r'''
#include <cstdio>
static long long gQ3Ent = 0, gQ3Pick = 0, gQ3Ub = 0, gQ3Decl = 0;
static long gQ3K = -1, gQ3N = -1, gQ3M = -1;
static long gQ3G = -1, gQ3C = -1, gQ3H = -1, gQ3Qs = -1, gQ3Ks = -1, gQ3StB = -1, gQ3Rst = -1;
static void V3Shape(long k, long n, long m, long rst) {
    if (gQ3K < 0) { gQ3K = k; gQ3N = n; gQ3M = m; gQ3Rst = rst; }
}
struct V3Dump {
    ~V3Dump() {
        void *fp = (void *)fopen("__LOG__", "a");
        if (!fp) { return; }
        fprintf((FILE *)fp,
                "k=%ld n=%ld m=%ld rst=%ld | ent=%lld pick=%lld G=%ld C=%ld hInO1=%ld qs=%ld kScal=%ld stB=%ld ub=%lld decl=%lld\n",
                gQ3K, gQ3N, gQ3M, gQ3Rst, gQ3Ent, gQ3Pick, gQ3G, gQ3C, gQ3H, gQ3Qs, gQ3Ks, gQ3StB,
                gQ3Ub, gQ3Decl);
        fclose((FILE *)fp);
    }
} gQ3D;
'''.replace('__LOG__', LOG.replace('\\', '/'))

INJ = [
    ('    if (a.seg || a.bn != 40) { return false; }\n'
     '    if (a.bid < 0 || a.bid >= 40) { return false; }',
     '    if (a.seg || a.bn != 40) { return false; }\n'
     '    if (a.bid < 0 || a.bid >= 40) { return false; }\n'
     '    __atomic_fetch_add(&gQ3Ent, 1, __ATOMIC_RELAXED);\n'
     '    V3Shape((long)a.k, (long)a.n, (long)a.m, 0L);'),
    ('    const int32_t rst = kW ? ((((int32_t)kk + 7) & ~7)) : (int32_t)kk;',
     '    const int32_t rst = kW ? ((((int32_t)kk + 7) & ~7)) : (int32_t)kk;\n'
     '    if (gQ3Rst < 0) { gQ3Rst = (long)rst; }'),
    ('                                G = gsC[ci]; C = cp; hInO1 = hO1c; qInO0 = qs;\n'
     '                                stB = stBc; kScal = (kW && !stg); picked = true;',
     '                                G = gsC[ci]; C = cp; hInO1 = hO1c; qInO0 = qs;\n'
     '                                stB = stBc; kScal = (kW && !stg); picked = true;\n'
     '                                __atomic_fetch_add(&gQ3Pick, 1, __ATOMIC_RELAXED);\n'
     '                                if (gQ3G < 0) { gQ3G = G; gQ3C = C; gQ3H = hInO1 ? 1 : 0;\n'
     '                                                gQ3Qs = qInO0; gQ3Ks = kScal ? 1 : 0; gQ3StB = (long)stB; }'),
    ('            if (!picked) { return false; }                        // 判据与核号无关 ⇒ 40 核一致回退',
     '            if (!picked) { __atomic_fetch_add(&gQ3Decl, 1, __ATOMIC_RELAXED); return false; }'),
    ('    for (int32_t j = 0; j < 8; ++j) { ixi.SetValue((uint32_t)j, j); }',
     '    __atomic_fetch_add(&gQ3Ub, 1, __ATOMIC_RELAXED);\n'
     '    for (int32_t j = 0; j < 8; ++j) { ixi.SetValue((uint32_t)j, j); }'),
]

CASES = [
    ('k12-n6000-m4320', 6000, 4320, 2, 12, 6.0),
    ('k31-n8192-m4320', 8192, 4320, 2, 31, 6.0),
    ('k12-n8192-m4320', 8192, 4320, 2, 12, 6.0),
    ('k12-n6000-m1000', 6000, 1000, 2, 12, 6.0),
]


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    t = io.open(kp, encoding='utf-8', newline='').read()
    assert t.count('struct RadiusCoreArgs {') == 1
    t = t.replace('struct RadiusCoreArgs {', HEAD + '\nstruct RadiusCoreArgs {')
    for old, new in INJ:
        assert t.count(old) == 1, '锚点命中 %d 次: %r' % (t.count(old), old[:70])
        t = t.replace(old, new)
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)

    spec = importlib.util.spec_from_file_location(
        'rs', os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py'))
    rs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rs)
    exe, cdt = rs.build_exe('v2228-probe-tmp', '_probe3')
    print('编译: OK  %.2f s  (%s)' % (cdt, os.path.basename(exe)))

    if os.path.exists(LOG):
        os.remove(LOG)
    okall = []
    bn = 40
    for name, n, m, d, k, r in CASES:
        c = rs.ab.case_of(name, n, m, d, k, r, ign=False, dtype='f32',
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 11,
                          nohit=False, same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(rs.OUTD, 'v2228p3_%s.txt' % name)
        raw, err = rs.ab.run(exe, c, out, bn)
        if raw is None:
            print('%-18s CRASH %s' % (name, (err or '')[-140:]))
            okall.append(False)
            continue
        ok, msg, _d = rs.cmp_gold(raw, c)
        print('%-18s %s  %s' % (name, 'PASS' if ok else 'FAIL', (msg or '')[:60]))
        okall.append(ok)

    print('-' * 120)
    hdr = ('%-18s %5s %4s %5s %4s %4s | %4s %4s %6s %4s %4s %6s %4s | %s' %
           ('case', 'k', 'rst', 'n', 'm', 'perN', 'ent', 'pick', 'G', 'C', 'qs', 'kScal', 'ub', 'hInO1(1=搬o1)'))
    print(hdr)
    lines = [l for l in io.open(LOG, encoding='utf-8', errors='replace').read().split('\n') if l.strip()]
    assert len(lines) == len(CASES), '日志行 %d != 用例 %d' % (len(lines), len(CASES))
    for i, ln in enumerate(lines):
        f = dict(kv.split('=', 1) for kv in ln.replace('|', ' ').split() if '=' in kv)
        nn, mm = int(f['n']), int(f['m'])
        print('%-18s %5s %4s %5s %4s %4.0f | %4s %4s %6s %4s %4s %6s %4s | %s' %
              (CASES[i][0], f['k'], f['rst'], f['n'], f['m'], float(nn) / 40.0,
               f['ent'], f['pick'], f['G'], f['C'], f['qs'], f['kScal'], f['ub'], f['hInO1']))
    shutil.rmtree(DST)
    print('临时探针包已删除: 存在=%s' % os.path.isdir(DST))
    print('RESULT: %s' % ('PASS' if all(okall) else 'FAIL'))


if __name__ == '__main__':
    main()
