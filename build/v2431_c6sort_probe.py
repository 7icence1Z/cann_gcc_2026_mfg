# -*- coding: utf-8 -*-
# =====================================================================
# [v2431_c6sort_probe] c6 判题形状下的「逐命中标量插入排序」执行计数 / 逐字节对拍
#
# 目的（Step 2 门禁 3+4）：
#   * 改前：数出 `for (int32_t t = 0; t < nhx; ++t)` 这条逐命中标量路的
#     进入次数、Σnhx、以及它所在阶段（reg 4 = 阶段 5）的 UB 标量读写价；
#   * 改后：同口径再数一次（应为 0），并数出整池排序臂（spOK）真正吃下的查询数；
#   * 两种包在**同一形状**上逐字节对拍，并与朴素全量扫 golden 逐 token 对拍；
#   * 判题拓扑 bn=40：每核 ok=0/1 计数 + Σnq == m 校验。
#
# 纪律：
#   * 只读包本体，所有插桩都发生在**本脚本自己生成的 TU 字符串**里
#     （提交包不含任何探针代码）；
#   * 输出/exe 只写 `build/v2431_sort_out/`（新目录，不碰 v2430_probe_out）。
#
# 用法：
#   python -X utf8 -B build/v2431_c6sort_probe.py [包名 ...]
#     ≥2 个包 ⇒ 额外做逐字节对拍（第 1 个当基准）
# =====================================================================
import io
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
SUITE = os.path.join(HERE, 'v2202_suite')
OUTD = os.path.join(HERE, 'v2431_sort_out')
sys.path.insert(0, SUITE)
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import numpy as np          # noqa: E402
import ab2dt as ab          # noqa: E402
import run_suite as rs      # noqa: E402

if not os.path.isdir(OUTD):
    os.makedirs(OUTD)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

M_C6 = 15232

DECL = rs.DECL + (
    'static long long g_c_in = 0;\n'
    'static long long g_c_out = 0;\n'
    'static long long g_c_inb = 0;\n'
    'static long long g_c_outb = 0;\n'
    'static long long g_rget[8];\n'
    'static long long g_rset[8];\n'
    'static thread_local int g_greg = 0;\n'
    'static long long g_hit_cnt = 0;   // 进入逐命中标量插入排序的查询数\n'
    'static long long g_hit_sum = 0;   // Σnhx\n'
    'static long long g_sp_cnt = 0;    // 整池排序臂（spOK）服务过的查询数\n'
    'static long long g_sp_sum = 0;    // 该臂 Σcnt（落槽数）\n'
    'static long long g_sc_cnt = 0;    // 逐命中标量臂服务过的查询数\n'
    'static long long g_sc_sum = 0;    // 该臂 Σcnt\n'
    'static int g_okv[64];             // 每核 RadiusGlobalCSR 返回值\n'
    'static long long g_okv_n = 0;\n'
    'static inline void R2431HIT(int n) {\n'
    '    __atomic_fetch_add(&g_hit_sum, (long long)n, __ATOMIC_RELAXED);\n'
    '    __atomic_fetch_add(&g_hit_cnt, 1LL, __ATOMIC_RELAXED);\n'
    '}\n'
    'static inline void R2431SPOK(int n) {\n'
    '    __atomic_fetch_add(&g_sp_sum, (long long)n, __ATOMIC_RELAXED);\n'
    '    __atomic_fetch_add(&g_sp_cnt, 1LL, __ATOMIC_RELAXED);\n'
    '}\n'
    'static inline void R2431SCAL(int n) {\n'
    '    __atomic_fetch_add(&g_sc_sum, (long long)n, __ATOMIC_RELAXED);\n'
    '    __atomic_fetch_add(&g_sc_cnt, 1LL, __ATOMIC_RELAXED);\n'
    '}\n')

DUMP = rs.DUMP + (
    '\nnamespace { struct V2431Dump { ~V2431Dump() {\n'
    '    fprintf(stderr, "CALL in=%lld out=%lld inb=%lld outb=%lld\\n",\n'
    '        g_c_in, g_c_out, g_c_inb, g_c_outb);\n'
    '    fprintf(stderr, "ARM spokq=%lld spokcnt=%lld scalq=%lld scalcnt=%lld\\n",\n'
    '        g_sp_cnt, g_sp_sum, g_sc_cnt, g_sc_sum);\n'
    '    fprintf(stderr, "HIT cnt=%lld sum=%lld\\n", g_hit_cnt, g_hit_sum);\n'
    '    fprintf(stderr, "SCAL get=%lld set=%lld getgm=%lld vec=%lld gath=%lld bar=%lld sf=%lld wait=%lld cmp=%lld gmsk=%lld\\n",\n'
    '        AscendC::g_n_get, AscendC::g_n_set, AscendC::g_n_get_gm, AscendC::g_n_vec, AscendC::g_n_gath,\n'
    '        AscendC::g_n_bar, AscendC::g_n_sf, AscendC::g_n_wait, AscendC::g_n_cmp, AscendC::g_n_gmsk);\n'
    '    for (int r = 0; r < 8; ++r) {\n'
    '        fprintf(stderr, "REG %d get=%lld set=%lld\\n", r, g_rget[r], g_rset[r]);\n'
    '    }\n'
    '    {   long long s1 = 0; long long s0 = 0;\n'
    '        for (int i = 0; i < 64; ++i) { if (g_okv[i]) { ++s1; } else if (i < (int)g_okv_n) { ++s0; } }\n'
    '        fprintf(stderr, "OKV n=%lld ok1=%lld ok0=%lld\\n", g_okv_n, s1, s0); }\n'
    '    fprintf(stderr, "PSUM qcell=%lld nsl=%lld used8=%lld G=%lld C=%lld sfalse=%lld strue=%lld qsarm6=%lld qbt=%lld\\n",\n'
    '        g_prb_sum[11], g_prb_sum[22], g_prb_sum[23], g_prb_sum[14], g_prb_sum[15],\n'
    '        g_prb_sum[1], g_prb_sum[2], g_prb_sum[6], g_prb_sum[12]);\n'
    '    for (int i = 0; i < 64; ++i) {\n'
    '        if (g_prb_cnt[i] != 0) {\n'
    '            fprintf(stderr, "PCNT %d n=%lld sum=%lld\\n", i, g_prb_cnt[i], g_prb_sum[i]);\n'
    '        }\n'
    '    }\n'
    '} } g_v2431_dump; }\n')


def patch_shim():
    """只加计数，不改语义（与 v2430 同口径）。"""
    sb = rs.SHIMBASE
    old = '    ++g_n_dcc; ++g_n_dc;'
    assert sb.count(old) == 1
    sb = sb.replace(old, old + ' __atomic_fetch_add(&g_c_in, 1LL, __ATOMIC_RELAXED);'
                              ' __atomic_fetch_add(&g_c_inb, (long long)(count * sizeof(T)), __ATOMIC_RELAXED);')
    old = ('inline void DataCopy(GlobalTensor<T> dst, const LocalTensor<T> &src, uint32_t count) {\n'
           '    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i];')
    assert sb.count(old) == 1
    sb = sb.replace(old, old.replace('{\n', '{\n    __atomic_fetch_add(&g_c_out, 1LL, __ATOMIC_RELAXED);'
                                          ' __atomic_fetch_add(&g_c_outb, (long long)(count * sizeof(T)), __ATOMIC_RELAXED);\n'))
    old = ('inline void DataCopyPad(GlobalTensor<T> dst, const LocalTensor<T> &src, DataCopyExtParams p) {\n'
           '    const uint32_t n = p.blockLen / (uint32_t)sizeof(T);')
    assert sb.count(old) == 1
    sb = sb.replace(old, old.replace('{\n', '{\n    __atomic_fetch_add(&g_c_out, 1LL, __ATOMIC_RELAXED);'
                                          ' __atomic_fetch_add(&g_c_outb, (long long)((uint64_t)p.blockLen *'
                                          ' (uint64_t)p.blockCount), __ATOMIC_RELAXED);\n'))
    old = '    (void)pp;\n    ++g_n_dc;'
    assert sb.count(old) == 1
    sb = sb.replace(old, '    (void)pp;\n    ++g_n_dc;\n'
                         '    __atomic_fetch_add(&g_c_in, 1LL, __ATOMIC_RELAXED);\n'
                         '    __atomic_fetch_add(&g_c_inb, (long long)((uint64_t)p.blockLen * (uint64_t)p.blockCount),'
                         ' __ATOMIC_RELAXED);')
    old = 'T GetValue(uint32_t i) const { ++g_n_get; return p[i]; }'
    assert sb.count(old) == 1
    sb = sb.replace(old, 'T GetValue(uint32_t i) const { ++g_n_get;'
                         ' __atomic_fetch_add(&g_rget[g_greg & 7], 1LL, __ATOMIC_RELAXED); return p[i]; }')
    old = 'void SetValue(uint32_t i, T v) { ++g_n_set; p[i] = v; }'
    assert sb.count(old) == 1
    sb = sb.replace(old, 'void SetValue(uint32_t i, T v) { ++g_n_set;'
                         ' __atomic_fetch_add(&g_rset[g_greg & 7], 1LL, __ATOMIC_RELAXED); p[i] = v; }')
    return sb, rs.SHIMTXT


def build(pkg, tag):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    # 每核 ok 落表（只加赋值，不改语义）
    old = '                    okv[(size_t)bid] = r ? 1 : 0;'
    assert drv.count(old) == 1, '每核 ok 锚点'
    drv = drv.replace(old, old + '\n                    g_okv[bid] = r ? 1 : 0;'
                               ' __atomic_fetch_add(&g_okv_n, 1LL, __ATOMIC_RELAXED);')
    src = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    core = ab.SIM.extract_core(src)
    for old, new in rs.INJ:
        assert core.count(old) == 1, 'INJ 锚点命中 %d 次: %s' % (core.count(old), old[:60])
        core = core.replace(old, new)
    # 逐命中标量插入排序循环的进入次数 + Σnhx
    hit_anchor = 'for (int32_t t = 0; t < nhx; ++t) {'
    assert core.count(hit_anchor) == 1, '逐命中循环锚点 %d' % core.count(hit_anchor)
    core = core.replace(hit_anchor, 'R2431HIT(nhx); ' + hit_anchor)
    # 两条臂各自的查询数（pCN 赋值点按文件顺序：#0 = spOK 臂，#1 = 逐命中标量臂）
    pcn = 'pCN[(uint32_t)qi] = (float)(int32_t)cnt;'
    assert core.count(pcn) == 4, 'pCN 赋值点 %d 个（应为 4：spOK/标量/两处兜底）' % core.count(pcn)
    i0 = core.find(pcn)
    core = core[:i0] + 'R2431SPOK(cnt); ' + core[i0:]
    i1 = core.find(pcn, core.find('} else {', i0))
    assert i1 > i0, 'pCN 第 2 点定位失败'
    core = core[:i1] + 'R2431SCAL(cnt); ' + core[i1:]
    # 阶段号（单调推进，只影响计数分桶）
    lines = core.split('\n')
    for num, reg in (('1', 1), ('2', 2), ('2b', 3), ('3', 4), ('4', 5), ('5', 6), ('6', 7)):
        pat = re.compile(r'//\s*#%s(?!\w)' % num)
        idx = [i for i, s in enumerate(lines) if 'syncAll();' in s and pat.search(s)]
        assert len(idx) == 1, '阶段锚点 #%s -> %r' % (num, idx)
        lines.insert(idx[0] + 1, '    g_greg = %d;' % reg)
    core = '\n'.join(lines)
    sb, st = patch_shim()
    parts = [
        '// 自动生成，勿手改（build/v2431_c6sort_probe.py）  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL, '#define RADIUS_PROBE 1\n' + HOOK,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1',
        sb, st,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core,
        rs.RUNTIME,
        drv + DUMP,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (pkg, tag))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (pkg, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    dt = time.monotonic() - t0
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % pkg)
    return exe, dt


HOOK = r'''
static long long g_prb_sum[64];
static long long g_prb_cnt[64];
inline void RadiusProbeHook(int id, int v) {
    if ((id < 0) || (id >= 64)) { return; }
    __atomic_fetch_add(&g_prb_sum[id], (long long)v, __ATOMIC_RELAXED);
    __atomic_fetch_add(&g_prb_cnt[id], 1, __ATOMIC_RELAXED);
}
'''


def parse(err):
    d = {'call': {}, 'sum': {}, 'pcnt': {}, 'reg': {}, 'okv': {}}
    for ln in (err or '').split('\n'):
        if ln.startswith('CALL '):
            for it in ln[5:].split():
                kv = it.split('=', 1)
                if len(kv) == 2:
                    d['call'][kv[0]] = int(kv[1])
        elif ln.startswith('REG '):
            t = ln.split()
            for it in t[2:]:
                kv = it.split('=', 1)
                if len(kv) == 2:
                    d['reg'][(int(t[1]), kv[0])] = int(kv[1])
        elif ln.startswith('PCNT '):
            t = ln.split()
            d['pcnt'][int(t[1])] = (int(t[2].split('=')[1]), int(t[3].split('=')[1]))
        elif ln.startswith('ARM ') or ln.startswith('OKV ') or ln.startswith('HIT ') \
                or ln.startswith('SCAL ') or ln.startswith('PSUM') or ln.startswith('SORT '):
            for it in ln.split()[1:]:
                kv = it.split('=', 1)
                if len(kv) == 2:
                    try:
                        d['sum'][kv[0]] = int(kv[1])
                    except ValueError:
                        pass
    return d


def case_c6():
    return ('c6-judge', dict(n=5184, m=15232, d=2, k=17, r=6.0, dtype='f32', half=400))


def _cloud(rng, m, half=400, step=0.5):
    return (rng.integers(-half, half + 1, size=(m, 2)) * step).astype(np.float32)


def _mk(gx, gy, r, k):
    return ab.REF._mk_case(gx, gy, np.float32(r), k, [0, int(gx.shape[0])], [0, int(gy.shape[0])],
                           ignore_same=False, dtype='f32')


def build_cases():
    """判题形状 + 手造边界。

    边界用例**必须沿用 c6 的稀疏几何**（n=5184 / half=400 ⇒ C≈1024、每格 ≈5 点 ⇒ 9 邻域池
    real ≈ 45 < 64）：只有这样 `real >= 64` 这道旧门才不成立，用例才有能力区分新旧门。
    n=4096/m=1024 的几何会把 C 压到几十 ⇒ 池长 160 左右 ⇒ 旧门本来就过 ⇒ 无判别力（实测已确认）。
    """
    cases = [case_c6()]
    rng = np.random.default_rng(2431)
    N, M, K = 5184, 15232, 17
    base = _cloud(rng, N)
    gy = _cloud(rng, M)
    cases.append(('b-full', _mk(base.copy(), gy, 60.0, K)))      # r 极大 ⇒ 每行顶满 K（超额截断）
    gy2 = (_cloud(rng, M) + np.float32(5000.0)).astype(np.float32)
    cases.append(('b-nohit', _mk(base.copy(), gy2, 6.0, K)))     # 全无命中 ⇒ 全空槽（CSR 臂内）
    cases.append(('b-r0', _mk(base.copy(), gy2, 0.0, K)))        # r=0 ⇒ 契约：全 (-1,-1)

    POS = [(0.0, 0.0), (150.0, 150.0), (-150.0, 150.0), (150.0, -150.0),
           (-150.0, -150.0), (0.0, 150.0), (0.0, -150.0), (-150.0, 0.0)]

    def cluster(nhit, ncl):
        gx = base.copy()
        for c in range(ncl):
            for t in range(nhit):
                gx[c * nhit + t] = np.float32(POS[c])
        # 抠掉与簇同点的填充点（否则命中数不再是整数 nhit）
        for i in range(ncl * nhit, N):
            for c in range(ncl):
                if gx[i][0] == np.float32(POS[c][0]) and gx[i][1] == np.float32(POS[c][1]):
                    gx[i] = np.float32((-199.5, -199.5))
                    break
        q = np.zeros((M, 2), dtype=np.float32)
        for c in range(ncl):
            q[c::ncl] = np.float32(POS[c])
        return _mk(gx, q, 0.25, K)     # r=0.25 < 0.5 格距 ⇒ 只有严格重合算命中

    cases.append(('b-exactK', cluster(17, 1)))   # 恰好 K 个重合点
    cases.append(('b-km1', cluster(16, 1)))      # K-1 ⇒ 1 个空槽
    cases.append(('b-kp1', cluster(18, 1)))      # K+1 ⇒ 必须截断
    cases.append(('b-dup', cluster(5, 6)))       # 6 簇 × 5 重合点、查询轮转 ⇒ 多格/重复点
    return cases


def main(argv):
    pkgs = argv[1:] or ['v2431-c6sort']
    cases = build_cases()
    res = {}
    print('=' * 118)
    print('[v2431_c6sort_probe] 逐命中标量插入排序：改前/改后执行计数 + 逐字节对拍（bn=40 判题拓扑）')
    print('=' * 118)
    exes = {}
    for pkg in pkgs:
        exe, dt = build(pkg, 'probe')
        exes[pkg] = exe
        print('  编译 %-22s %.2f s' % (pkg, dt))
    for name, sp in cases:
        if name == 'c6-judge':
            c = ab.case_of(name, **sp)[1]
        else:
            c = sp
        print('-' * 118)
        print('[%s]  n=%d m=%d k=%d' % (name, int(np.asarray(c.x).shape[0]), int(np.asarray(c.y).shape[0]),
                                        int(c.k)))
        mm = int(np.asarray(c.y).shape[0])
        for pkg in pkgs:
            out = os.path.join(OUTD, '%s_%s.txt' % (name, pkg))
            raw, err = ab.run(exes[pkg], c, out, 40)
            d = parse(err)
            res[(pkg, name)] = (raw, d)
            if raw is None:
                print('  %-22s CRASH  %s' % (pkg, (err or '')[-400:]))
                continue
            ok, why, det = rs.cmp_gold(raw, c)
            s = d['sum']
            rg = d['reg']
            g5 = rg.get((6, 'get'), 0) + rg.get((6, 'set'), 0)
            print('  %-22s golden=%-4s %s' % (pkg, 'OK' if ok else 'DIFF', det[:60]))
            print('     每核ok: ok1=%d ok0=%d | Σnq=%d (m=%d %s) | csrok=%d'
                  % (s.get('ok1', 0), s.get('ok0', 0), s.get('qcell', 0), mm,
                     'OK' if s.get('qcell', 0) == mm else '**MISMATCH**', s.get('csrok', 0)))
            print('     逐命中路: 查询=%d Σnhx=%d | spOK臂: 查询=%d Σcnt=%d | 标量臂: 查询=%d Σcnt=%d'
                  % (s.get('cnt', 0), s.get('sum', 0), s.get('spokq', 0), s.get('spokcnt', 0),
                     s.get('scalq', 0), s.get('scalcnt', 0)))
            print('     spOK池: 次数=%d Σused=%d | qsarm=%d | poolg=%d | 阶段5 UB标量=%d (%.3f/查询)'
                  % (d['pcnt'].get(2, (0, 0))[0], d['pcnt'].get(2, (0, 0))[1],
                     s.get('qsarm', 0), s.get('poolg', 0), g5, g5 / float(mm)))
            print('     搬运: GM->UB %d / UB->GM %d (%.3f 条/查询) | vec=%d gath=%d bar=%d sort32=%d mrg=%d'
                  % (d['call'].get('in', 0), d['call'].get('out', 0),
                     (d['call'].get('in', 0) + d['call'].get('out', 0)) / float(mm),
                     s.get('vec', 0), s.get('gath', 0), s.get('bar', 0),
                     s.get('sort32', 0), s.get('mrg', 0)))
    if len(pkgs) >= 2:
        print('=' * 118)
        print('逐字节对拍（基准 = %s）' % pkgs[0])
        for name, _ in cases:
            a = res.get((pkgs[0], name), (None, {}))[0]
            bad = []
            for pkg in pkgs[1:]:
                b = res.get((pkg, name), (None, {}))[0]
                if a is None or b is None:
                    bad.append('%s:CRASH' % pkg)
                elif a != b:
                    bad.append('%s:DIFF' % pkg)
            print('  %-10s %s' % (name, 'OK' if not bad else ' '.join(bad)))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
