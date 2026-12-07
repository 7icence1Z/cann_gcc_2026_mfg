# -*- coding: utf-8 -*-
"""v2228 问题 1 定性探针 v2：直接量 `RadiusGlobalCSR` 入口（v1 的调用点计数与 `stg` 矛盾，
   故改为函数内入口计数，避免"调用点没走但函数体走了"这种无法自洽的读数）。"""
import importlib.util
import io
import os
import shutil
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2224-c6-break')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2228-probe-tmp')
LOG = os.path.join(ROOT, 'build', 'v2228_csr', '_probe2.log')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

HEAD = r'''
#include <cstdio>
static long long gQ2Ent = 0, gQ2Ok = 0, gQ2Stg = 0, gQ2Decl = 0, gQ2Ub = 0, gQ2CsrF = 0;
static long gQ2K = -1, gQ2N = -1, gQ2M = -1, gQ2Kw = -1;
static void V2Shape(long k, long n, long m) { if (gQ2K < 0) { gQ2K = k; gQ2N = n; gQ2M = m; } }
struct V2Dump {
    ~V2Dump() {
        void *fp = (void *)fopen("__LOG__", "a");
        if (!fp) { return; }
        fprintf((FILE *)fp, "k=%ld n=%ld m=%ld kw=%ld | ent=%lld ok=%lld stg=%lld decl=%lld ub=%lld rowfail=%lld\n",
                gQ2K, gQ2N, gQ2M, gQ2Kw, gQ2Ent, gQ2Ok, gQ2Stg, gQ2Decl, gQ2Ub, gQ2CsrF);
        fclose((FILE *)fp);
    }
} gQ2D;
'''.replace('__LOG__', LOG.replace('\\', '/'))

ENTRY = ('    if (a.seg || a.bn != 40) { return false; }\n'
         '    if (a.bid < 0 || a.bid >= 40) { return false; }')
ENTRY_NEW = ('    if (a.seg || a.bn != 40) { return false; }\n'
             '    if (a.bid < 0 || a.bid >= 40) { return false; }\n'
             '    __atomic_fetch_add(&gQ2Ent, 1, __ATOMIC_RELAXED);\n'
             '    if (gQ2Kw < 0) { gQ2Kw = ((a.k & 7) != 0) ? 1 : 0; }')

KW = ('    const bool kW = ((a.k & 7) != 0);\n    const bool kAln = ((a.k & 3) != 0);')
KW_NEW = ('    const bool kW = ((a.k & 7) != 0);\n    const bool kAln = ((a.k & 3) != 0);\n'
          '    V2Shape((long)a.k, (long)a.n, (long)a.m);')

# 每个 return false 都计一次（只做 D=2 实例里的那些，用统一文本，count 校验）
FAILS = [
    '    if (a.m < (kW ? (int64_t)1024 : (int64_t)512)) { return false; }\n',
    '    if (!kAny) {\n',
    '        if (kW) {\n            if (!((DD == 2) && !FP16 && a.k >= 9 && a.k <= 31 && a.n >= 4096 && a.n <= 8192)) { return false; }\n',
    '    if (nq > (int64_t)RadiusCsrUB<DD>::pcap) { return false; }\n',
]
INJ = [
    (ENTRY, ENTRY_NEW),
    (KW, KW_NEW),
    ('            bool picked = false;\n            for (int32_t ci = ci0; ci < 5 && !picked; ++ci) {',
     '            __atomic_fetch_add(&gQ2Stg, 1, __ATOMIC_RELAXED);\n'
     '            bool picked = false;\n            for (int32_t ci = ci0; ci < 5 && !picked; ++ci) {'),
    ('            if (!picked) { return false; }                        // 判据与核号无关 ⇒ 40 核一致回退',
     '            if (!picked) { __atomic_fetch_add(&gQ2Decl, 1, __ATOMIC_RELAXED); return false; }'),
    ('    for (int32_t j = 0; j < 8; ++j) { ixi.SetValue((uint32_t)j, j); }',
     '    __atomic_fetch_add(&gQ2Ub, 1, __ATOMIC_RELAXED);\n'
     '    for (int32_t j = 0; j < 8; ++j) { ixi.SetValue((uint32_t)j, j); }'),
    # 成功出口：RadiusGlobalCSR 末尾 return true
    (FAILS[2], FAILS[2].replace('{ return false; }',
                                '{ __atomic_fetch_add(&gQ2CsrF, 1, __ATOMIC_RELAXED); return false; }')),
]

CASES = [
    ('k12-n6000-m4320', 6000, 4320, 2, 12, 6.0, 40),
    ('k09-n6000-m4320', 6000, 4320, 2,  9, 6.0, 40),
    ('k31-n8192-m4320', 8192, 4320, 2, 31, 6.0, 40),
    ('k16-n6000-m4320', 6000, 4320, 2, 16, 6.0, 40),
    ('k12-n6000-m1000', 6000, 1000, 2, 12, 6.0, 40),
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
    exe, cdt = rs.build_exe('v2228-probe-tmp', '_probe2')
    print('编译: OK  %.2f s  (%s)' % (cdt, os.path.basename(exe)))

    if os.path.exists(LOG):
        os.remove(LOG)
    verdicts = []
    for name, n, m, d, k, r, bn in CASES:
        c = rs.ab.case_of(name, n, m, d, k, r, ign=False, dtype='f32',
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 11,
                          nohit=False, same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(rs.OUTD, 'v2228p2_%s.txt' % name)
        raw, err = rs.ab.run(exe, c, out, bn)
        if raw is None:
            print('%-18s CRASH %s' % (name, (err or '')[-140:]))
            verdicts.append(False)
            continue
        ok, msg, _d = rs.cmp_gold(raw, c)
        print('%-18s %s  %s' % (name, 'PASS' if ok else 'FAIL', (msg or '')[:60]))
        verdicts.append(ok)

    print('-' * 104)
    print('%-18s %5s %5s %6s %4s | %4s %4s %4s %5s %4s %6s | %s' %
          ('case', 'k', 'n', 'm', 'kw', 'ent', 'ok', 'stg', 'decl', 'ub', 'kwfail', '结论'))
    lines = [l for l in io.open(LOG, encoding='utf-8', errors='replace').read().split('\n') if l.strip()]
    assert len(lines) == len(CASES), '日志行 %d != 用例 %d' % (len(lines), len(CASES))
    for i, ln in enumerate(lines):
        f = dict(kv.split('=', 1) for kv in ln.replace('|', ' ').split() if '=' in kv)
        ent, ub, decl = int(f['ent']), int(f['ub']), int(f['decl'])
        if ent >= 40 and ub == 0 and decl == 0:
            v = 'CSR 当家（40/40 核，未退）'
        elif ent >= 40 and ub >= 40:
            v = 'CSR 试过、全退 ⇒ UbDirect（decl=%s）' % f['decl']
        elif ent == 0 and ub >= 40:
            v = 'CSR 门口就被拒 ⇒ UbDirect'
        else:
            v = 'ent=%d ub=%d 需细看' % (ent, ub)
        print('%-18s %5s %5s %6s %4s | %4d %4d %4d %5s %4d %6s | %s' %
              (CASES[i][0], f['k'], f['n'], f['m'], f['kw'], ent, int(f['ok']), int(f['stg']),
               f['decl'], ub, f['rowfail'], v))
    shutil.rmtree(DST)
    print('临时探针包已删除: 存在=%s' % os.path.isdir(DST))
    print('RESULT: %s' % ('PASS' if all(verdicts) else 'FAIL'))


if __name__ == '__main__':
    main()
