# -*- coding: utf-8 -*-
"""c4scalar 标量站点定位仪（Step-0）。

目的：把 c4（`RadiusGlobalCSR<2,false>`）每查询 294 次 UB 标量访问（get+set）
**逐站点**归属到 `op_kernel/radius.cpp` 的行号，并给出次数。

做法：只在内存里改 TU 文本（`ops/radius/**` 一个字节不动）：
  ① shim 的 `LocalTensor::GetValue/SetValue`、`GlobalTensor::GetValue` 三处
     加 `__attribute__((noinline))` + `__builtin_return_address(0)` 上报；
  ② 用带 `#line` 的 TU 把返回地址经 `addr2line` 映射回 `radius.cpp` 行号；
  ③ 同时保留 `g_n_get/g_n_set` 总量，**校验 Σ站点 == 总量**。

用法：python -X utf8 -B build/c4scalar/site_probe.py v2523-c4dbl
"""
import io
import os
import re
import subprocess
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build'))
import run_suite as RS  # noqa: E402

ab = RS.ab
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2523-c4dbl'
BN = 40
KLINE = 12          # radius.cpp 里 [CORE-BEGIN] 所在行（本包 12）
KFILE = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')

SITE_DECL = r'''
// ---- [c4scalar] 标量站点计数器：key = (PC<<2)|kind ----
struct C4SiteEnt { long long key; long long cnt; };
static C4SiteEnt g_c4site[8192];
static void c4s_hit(int k, void *ra) __attribute__((noinline, unused));
static void c4s_hit(int k, void *ra) {
    const long long key = (((long long)(unsigned long long)ra) << 2) | (long long)(k & 3);
    unsigned long long h = (unsigned long long)key * 2654435761ull;
    unsigned ix = (unsigned)((h >> 13) & 8191ull);
    for (int pr = 0; pr < 96; ++pr) {
        C4SiteEnt *e = &g_c4site[(ix + (unsigned)pr) & 8191u];
        long long cur = __atomic_load_n(&e->key, __ATOMIC_ACQUIRE);
        if (cur == key) { __atomic_fetch_add(&e->cnt, 1, __ATOMIC_RELAXED); return; }
        if (cur == 0) {
            long long z = 0;
            if (__atomic_compare_exchange_n(&e->key, &z, key, false,
                                            __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
                __atomic_fetch_add(&e->cnt, 1, __ATOMIC_RELAXED); return;
            }
            if (z == key) { __atomic_fetch_add(&e->cnt, 1, __ATOMIC_RELAXED); return; }
        }
    }
}
'''

SITE_DUMP = r'''
namespace { struct C4SiteDump { ~C4SiteDump() {
    fprintf(stderr, "SITEANCHOR %llu\n", (unsigned long long)(void *)&main);
    for (int i = 0; i < 8192; ++i) {
        if (g_c4site[i].key != 0 && g_c4site[i].cnt != 0) {
            fprintf(stderr, "SITE %lld %lld\n", g_c4site[i].key, g_c4site[i].cnt);
        }
    }
    fprintf(stderr, "SITETOT %lld %lld %lld\n", g_n_get, g_n_set, g_n_get_gm);
    fprintf(stderr, "SITEVEC %lld %lld %lld %lld %lld\n", g_n_vec, g_n_bar, g_n_dcc, g_n_gath, g_n_dc);
} } g_c4site_dump; }
'''

NOISE = [
    ('for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int64_t)src.GetValue((uint32_t)k)); }',
     'for (int32_t k = 0; k < count; ++k) { dst.p[k] = (int64_t)src.p[k]; }'),
    ('for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int32_t)src.GetValue((uint32_t)k)); }',
     'for (int32_t k = 0; k < count; ++k) { dst.p[k] = (int32_t)src.p[k]; }'),
    ('        const float v = s0.GetValue(k) * s1.GetValue(k);\n        dst.SetValue(k, dst.GetValue(k) + v);',
     '        const float v = s0.p[k] * s1.p[k];\n        dst.p[k] = dst.p[k] + v;'),
]

ACCESSORS = [    ('    T GetValue(uint32_t i) const { ++g_n_get; return p[i]; }',
     '    __attribute__((noinline)) T GetValue(uint32_t i) const { c4s_hit(0, __builtin_return_address(0)); ++g_n_get; return p[i]; }'),
    ('    void SetValue(uint32_t i, T v) { ++g_n_set; p[i] = v; }',
     '    __attribute__((noinline)) void SetValue(uint32_t i, T v) { c4s_hit(1, __builtin_return_address(0)); ++g_n_set; p[i] = v; }'),
    ('    T GetValue(uint32_t i) const { ++g_n_get_gm; return p[i]; }',
     '    __attribute__((noinline)) T GetValue(uint32_t i) const { c4s_hit(2, __builtin_return_address(0)); ++g_n_get_gm; return p[i]; }'),
]


def build_exe(pkg):
    sb, st = RS.SHIMBASE, RS.SHIMTXT
    for old, new in ACCESSORS:
        assert sb.count(old) == 1, 'accessor 锚点命中 %d: %s' % (sb.count(old), old[:50])
        sb = sb.replace(old, new)
    sb = SITE_DECL + sb
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(KFILE)
    # [关键] 中性化「本地门禁专用」的 shim 覆盖（L1239-1259，`#if defined(FPGATE_LAND)`）：
    #   它们在真机不存在（真机走向量 `Cast` 指令），但在本机是**逐元素 SetValue/GetValue 循环**
    #   ⇒ 会把标量计数膨胀 ~2.1 M 次。改成裸指针访问后，站点表只剩**真机也存在的标量访问**。
    for old, new in NOISE:
        n = core.count(old)
        assert n == 1, 'shim 覆盖锚点命中 %d 次: %s' % (n, old[:60])
        core = core.replace(old, new)
    for old, new in RS.INJ:
        n = core.count(old)
        assert n == 1, '插桩锚点命中 %d 次: %s' % (n, old[:70])
        core = core.replace(old, new)
    parts = [
        '// auto (build/c4scalar/site_probe.py) pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        RS.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', sb, st,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        '#line %d "radius.cpp"' % KLINE, core, RS.RUNTIME, drv + RS.DUMP + SITE_DUMP,
    ]
    tu = os.path.join(RS.OUTD, '_tu_site_%s.cpp' % pkg)
    exe = os.path.join(RS.OUTD, '_site_%s.exe' % pkg)
    os.makedirs(RS.OUTD, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    cmd = [ab.GXX, '-O2', '-g', '-no-pie', '-fno-ipa-icf', '-std=c++17', '-w',
           '-pthread', tu, '-o', exe]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode != 0:
        print((r.stdout or '') + (r.stderr or '')[-8000:])
        raise SystemExit('compile failed')
    print('[build] %s (%d B)' % (exe, os.path.getsize(exe)))
    return exe, tu


def nm_main(exe):
    r = subprocess.run([r'C:\mingw64\bin\nm.exe', exe], capture_output=True, text=True)
    for ln in r.stdout.split('\n'):
        p = ln.split()
        if len(p) == 3 and p[2] == 'main' and p[1] in ('T', 't'):
            return int(p[0], 16)
    raise SystemExit('nm: main 未找到')


def addr2line(exe, addrs):
    out = []
    for i in range(0, len(addrs), 400):
        chunk = addrs[i:i + 400]
        r = subprocess.run([r'C:\mingw64\bin\addr2line.exe', '-e', exe, '-f', '-C'] + chunk,
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        out.extend(r.stdout.split('\n'))
    return out


def main():
    exe, tu = build_exe(PKG)
    name = 'c4-n24025-m7585-k64-f32'
    c = ab.case_of(name, 24025, 7585, 2, 64, 6.0, ign=False, dtype='f32',
                   seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                   same=False, bx=1, by=1, half=400)[1]
    out = os.path.join(RS.OUTD, 'site_%s.txt' % name)
    raw, err = ab.run(exe, c, out, BN)
    if raw is None:
        raise SystemExit('CRASH %s' % (err or '')[-400:])
    ok, msg, det = RS.cmp_gold(raw, c)
    print('case %s  ok=%s  (%s)' % (name, 'PASS' if ok else 'FAIL', det))
    sites, anchor, tot = [], None, None
    for ln in (err or '').split('\n'):
        if ln.startswith('SITE '):
            p = ln[5:].split()
            sites.append((int(p[0]), int(p[1])))
        elif ln.startswith('SITEANCHOR '):
            anchor = int(ln.split()[1])
        elif ln.startswith('SITETOT '):
            tot = [int(x) for x in ln.split()[1:]]
        elif ln.startswith('SITEVEC '):
            print('SITEVEC vec=%s bar=%s dcc=%s gath=%s dc=%s' % tuple(ln.split()[1:]))
    if anchor is None:
        raise SystemExit('没有 SITEANCHOR（钩子未触发？）')
    print('SITETOT get=%d set=%d getgm=%d   站点数=%d' % (tot[0], tot[1], tot[2], len(sites)))
    m0 = nm_main(exe)
    addrs = ['0x%x' % (m0 + (k >> 2) - anchor) for k, _ in sites]
    a2l = addr2line(exe, addrs)
    rows = []
    for i, (key, cnt) in enumerate(sites):
        fn = a2l[2 * i] if 2 * i < len(a2l) else '?'
        loc = a2l[2 * i + 1] if 2 * i + 1 < len(a2l) else '?'
        kind = key & 3
        rows.append((loc, fn, kind, cnt))
    rows.sort(key=lambda x: -x[3])
    print('%-28s %-4s %8s %8s   %s' % ('file:line', 'kind', 'count', '/query', 'func'))
    agg = {}
    for loc, fn, kind, cnt in rows:
        agg[loc] = agg.get(loc, 0) + cnt
    for loc, fn, kind, cnt in rows:
        print('%-28s %-4s %8d %8.2f   %s' % (loc, 'SET' if kind == 1 else ('GM' if kind == 2 else 'GET'),
                                            cnt, cnt / 7585.0, fn[:60]))
    print('---- 按行合并（次数降序）----')
    for loc, cnt in sorted(agg.items(), key=lambda x: -x[1]):
        print('%-28s %8d  %8.2f/query' % (loc, cnt, cnt / 7585.0))
    s = sum(c for _, _, _, c in rows)
    print('Σ站点 = %d = %.2f/query   (get+set 总量 %d = %.2f/query)' %
          (s, s / 7585.0, tot[0] + tot[1], (tot[0] + tot[1]) / 7585.0))


if __name__ == '__main__':
    main()
