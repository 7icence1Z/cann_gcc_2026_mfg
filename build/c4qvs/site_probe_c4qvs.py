# -*- coding: utf-8 -*-
"""build/c4qvs/site_probe_c4qvs.py —— c4 标量站点 + 流水旗标站点定位（父包 v2571-yub，40 核）。

两种口径（--mode）：
  stub  = 保留 `#if defined(FPGATE_LAND)` 的逐元素 Cast/MulAddDst 循环（= 现有门禁 TU 的形态）
  clean = 把它们换成裸 `.p[k]` 访问（= 判题机上单条向量 Cast/MulAddDst 的行为）

计数器 kind：0=UB GetValue 1=UB SetValue 2=GM GetValue 3=SetFlag 4=WaitFlag
用法：
  python -X utf8 -B build/c4qvs/site_probe_c4qvs.py --mode=stub
  python -X utf8 -B build/c4qvs/site_probe_c4qvs.py --mode=clean
"""
import io
import os
import subprocess
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build'))
import run_suite as RS  # noqa: E402

ab = RS.ab
OUTD = os.path.join(HERE, '_out')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

PKG = 'v2571-yub'
BN = 40
KLINE = 12
KFILE = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
KM = 7585
MODE = 'stub'
for a in sys.argv[1:]:
    if a.startswith('--mode='):
        MODE = a.split('=', 1)[1]
assert MODE in ('stub', 'clean'), MODE

SITE_DECL = r'''
// ---- [c4qvs] 站点计数器：key = (PC<<3)|kind ----
struct C4SiteEnt { long long key; long long cnt; };
static C4SiteEnt g_c4site[16384];
static void c4s_hit(int k, void *ra) __attribute__((noinline, unused));
static void c4s_hit(int k, void *ra) {
    const long long key = (((long long)(unsigned long long)ra) << 3) | (long long)(k & 7);
    unsigned long long h = (unsigned long long)key * 2654435761ull;
    unsigned ix = (unsigned)((h >> 13) & 16383ull);
    for (int pr = 0; pr < 128; ++pr) {
        C4SiteEnt *e = &g_c4site[(ix + (unsigned)pr) & 16383u];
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
    for (int i = 0; i < 16384; ++i) {
        if (g_c4site[i].key != 0 && g_c4site[i].cnt != 0) {
            fprintf(stderr, "SITE %lld %lld\n", g_c4site[i].key, g_c4site[i].cnt);
        }
    }
    fprintf(stderr, "SITETOT %lld %lld %lld\n", g_n_get, g_n_set, g_n_get_gm);
    fprintf(stderr, "SITEVEC %lld %lld %lld %lld %lld %lld %lld\n",
            g_n_vec, g_n_bar, g_n_dcc, g_n_gath, g_n_dc, g_n_sf, g_n_wait);
} } g_c4site_dump; }
'''

# 判题机不存在的「本地门禁实现」：Cast(int64<-int32) / Cast(int32<-float) / MulAddDst
NOISE = [
    ('for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int64_t)src.GetValue((uint32_t)k)); }',
     'for (int32_t k = 0; k < count; ++k) { dst.p[k] = (int64_t)src.p[k]; }'),
    ('for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int32_t)src.GetValue((uint32_t)k)); }',
     'for (int32_t k = 0; k < count; ++k) { dst.p[k] = (int32_t)src.p[k]; }'),
    ('        const float v = s0.GetValue(k) * s1.GetValue(k);\n        dst.SetValue(k, dst.GetValue(k) + v);',
     '        const float v = s0.p[k] * s1.p[k];\n        dst.p[k] = dst.p[k] + v;'),
]

ACCESSORS = [
    ('    T GetValue(uint32_t i) const { ++g_n_get; return p[i]; }',
     '    __attribute__((noinline)) T GetValue(uint32_t i) const { c4s_hit(0, __builtin_return_address(0)); __atomic_fetch_add(&g_n_get, 1LL, __ATOMIC_RELAXED); return p[i]; }'),
    ('    void SetValue(uint32_t i, T v) { ++g_n_set; p[i] = v; }',
     '    __attribute__((noinline)) void SetValue(uint32_t i, T v) { c4s_hit(1, __builtin_return_address(0)); __atomic_fetch_add(&g_n_set, 1LL, __ATOMIC_RELAXED); p[i] = v; }'),
    ('    T GetValue(uint32_t i) const { ++g_n_get_gm; return p[i]; }',
     '    __attribute__((noinline)) T GetValue(uint32_t i) const { c4s_hit(2, __builtin_return_address(0)); __atomic_fetch_add(&g_n_get_gm, 1LL, __ATOMIC_RELAXED); return p[i]; }'),
    ('template <HardEvent E> inline void SetFlag(int32_t) { ++g_n_sf; }',
     'template <HardEvent E> __attribute__((noinline)) inline void SetFlag(int32_t) { c4s_hit(3, __builtin_return_address(0)); __atomic_fetch_add(&g_n_sf, 1LL, __ATOMIC_RELAXED); }'),
    ('template <HardEvent E> inline void WaitFlag(int32_t) { ++g_n_wait; }',
     'template <HardEvent E> __attribute__((noinline)) inline void WaitFlag(int32_t) { c4s_hit(4, __builtin_return_address(0)); __atomic_fetch_add(&g_n_wait, 1LL, __ATOMIC_RELAXED); }'),
]


def build_exe():
    sb, st = RS.SHIMBASE, RS.SHIMTXT
    for old, new in ACCESSORS:
        assert sb.count(old) == 1, 'accessor 锚点命中 %d: %s' % (sb.count(old), old[:60])
        sb = sb.replace(old, new)
    sb = SITE_DECL + sb
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(KFILE)
    if MODE == 'clean':
        for old, new in NOISE:
            n = core.count(old)
            assert n == 1, 'shim 覆盖锚点命中 %d 次: %s' % (n, old[:60])
            core = core.replace(old, new)
    for old, new in RS.INJ:
        n = core.count(old)
        assert n == 1, '插桩锚点命中 %d 次: %s' % (n, old[:70])
        core = core.replace(old, new)
    parts = [
        '// auto (build/c4qvs/site_probe_c4qvs.py) pkg=%s mode=%s' % (PKG, MODE),
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        RS.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', sb, st,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        '#line %d "radius.cpp"' % KLINE, core, RS.RUNTIME, drv + RS.DUMP + SITE_DUMP,
    ]
    tu = os.path.join(OUTD, '_tu_site_%s_%s.cpp' % (PKG, MODE))
    exe = os.path.join(OUTD, '_site_%s_%s.exe' % (PKG, MODE))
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


KIND = {0: 'GET', 1: 'SET', 2: 'GM', 3: 'SETFLAG', 4: 'WAIT'}


def main():
    exe, tu = build_exe()
    name = 'c4-n24025-m7585-k64-f32'
    c = ab.case_of(name, 24025, 7585, 2, 64, 6.0, ign=False, dtype='f32',
                   seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                   same=False, bx=1, by=1, half=400)[1]
    out = os.path.join(OUTD, 'site_%s_%s.txt' % (name, MODE))
    raw, err = ab.run(exe, c, out, BN)
    if raw is None:
        raise SystemExit('CRASH %s' % (err or '')[-400:])
    ok, msg, det = RS.cmp_gold(raw, c)
    print('case %s  ok=%s  (%s)' % (name, 'PASS' if ok else 'FAIL', det))
    sites, anchor, tot, vec = [], None, None, None
    for ln in (err or '').split('\n'):
        if ln.startswith('SITE '):
            p = ln[5:].split()
            sites.append((int(p[0]), int(p[1])))
        elif ln.startswith('SITEANCHOR '):
            anchor = int(ln.split()[1])
        elif ln.startswith('SITETOT '):
            tot = [int(x) for x in ln.split()[1:]]
        elif ln.startswith('SITEVEC '):
            vec = [int(x) for x in ln.split()[1:]]
    if anchor is None:
        raise SystemExit('没有 SITEANCHOR（钩子未触发？）')
    print('SITETOT get=%d set=%d getgm=%d   站点数=%d' % (tot[0], tot[1], tot[2], len(sites)))
    print('SITEVEC vec=%d bar=%d dcc=%d gath=%d dc=%d sf=%d wait=%d' % tuple(vec))
    m0 = nm_main(exe)
    addrs = ['0x%x' % (m0 + (k >> 3) - anchor) for k, _ in sites]
    a2l = addr2line(exe, addrs)
    rows = []
    for i, (key, cnt) in enumerate(sites):
        fn = a2l[2 * i] if 2 * i < len(a2l) else '?'
        loc = a2l[2 * i + 1] if 2 * i + 1 < len(a2l) else '?'
        rows.append((loc, fn, key & 7, cnt))
    lines = []

    def dump(kinds, title):
        sel = [r for r in rows if r[2] in kinds]
        sel.sort(key=lambda x: -x[3])
        lines.append('==== %s ====' % title)
        lines.append('%-30s %-8s %10s %9s   %s' % ('file:line', 'kind', 'count', '/query', 'func'))
        for loc, fn, kind, cnt in sel:
            lines.append('%-30s %-8s %10d %9.2f   %s' % (
                loc, KIND[kind], cnt, cnt / float(KM), fn[:56]))
        agg = {}
        for loc, fn, kind, cnt in sel:
            agg[(loc, KIND[kind])] = agg.get((loc, KIND[kind]), 0) + cnt
        lines.append('---- 按 (行,kind) 合并 ----')
        for (loc, kd), cnt in sorted(agg.items(), key=lambda x: -x[1]):
            lines.append('%-30s %-8s %10d  %9.3f/query' % (loc, kd, cnt, cnt / float(KM)))
        s = sum(r[3] for r in sel)
        lines.append('Σ%s = %d = %.2f/query' % (title, s, s / float(KM)))
        return s

    s1 = dump((0, 1, 2), '标量访问')
    lines.append('')
    s2 = dump((3,), 'SetFlag')
    lines.append('')
    s3 = dump((4,), 'WaitFlag')
    lines.append('')
    lines.append('汇总结论：scalar=%d(%.2f/q)  sf=%d(%.3f/q)  wait=%d(%.3f/q)' % (
        s1, s1 / float(KM), s2, s2 / float(KM), s3, s3 / float(KM)))
    txt = '\n'.join(lines)
    print(txt)
    outp = os.path.join(HERE, 'SITE_%s_%s.txt' % (PKG, MODE))
    with io.open(outp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt + '\n')
    print('[out] %s' % outp)


if __name__ == '__main__':
    main()
