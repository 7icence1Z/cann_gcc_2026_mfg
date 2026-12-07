# -*- coding: utf-8 -*-
"""`RadiusTile4Scan` 标量账（get / set）分箱普查 —— 按**行号**归因，带 100% 闭合校验。

三件事：
  1. **臂判定**（实测，不推断）：每个形状打印 `t4` / `k32` / `csrok` / `csrno` / `Σnq`。
     `Tile4Scan` L1295 有 `kk > 32 ⇒ return false`，所以"c3 也在 Tile4"必须先量。
  2. **作用域分段**：在 `Tile4Scan` 入口放 RAII（`CT4Zone`），把冻结 shim 的
     `LocalTensor::GetValue/SetValue` 计数拆成"Tile4 体内 / 体外"两份；
     shim 自带计数器同时改成原子（原版 `++g_n_get` 在 40 线程下会丢数）。
  3. **逐站点归因**：`Tile4Scan` 及其唯一被调含标量的函数 `RadiusBandHit`
     一共 **6 个 `GetValue` 站点 + 10 个 `SetValue` 站点**，全部插原子计数器。
     闭合判据：`Σ站点 == 体内计数`（体内残差必须为 0）。

用法：
    python -B build/c6own/t4_get_census.py [包名]     # 默认 v2335-us4-fma（基线）
"""
import io
import os
import subprocess
import sys
import time
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab
_ARGS = [a for a in sys.argv[1:] if not a.startswith('--')]
PKG = _ARGS[0] if _ARGS else 'v2335-us4-fma'
NB512 = '--nb512' in sys.argv
BN = 40
C6FRAME = 811          # c6 每查询帧 cycle（我方模型）
C6NQ = 381             # c6 每核查询数
UBSC = 7.4             # UB 标量访问单价 cycle

GET_SITES = [
    ('g1_qy0', 'y0v[na] = qy0.GetValue((uint32_t)q);', 'per query once（cntA<kk 时）'),
    ('g2_qy1', 'y1v[na] = qy1.GetValue((uint32_t)q);', 'per query once（cntA<kk 时）'),
    ('g3_sel2', 'if (((uint32_t)r & 1u) == 0u) { curw = (uint64_t)sel2.GetValue((uint32_t)(r >> 1)); }',
     'per (query,cand/2)（r 偶数）'),
    ('g4_d2i', 'const uint32_t w = (uint32_t)d2i.GetValue(liD2 >> 1u);', 'per (query,cand) hfast 档'),
    ('g5_c0', 'const float a0 = c0.GetValue(li) - y0;', 'per (query,cand) hfast 且带未过'),
    ('g6_c1', 'const float a1 = c1.GetValue(li) - y1;', 'per (query,cand) hfast 且带未过'),
]
SET_SITES = [
    ('s1_ix64', 'ix64.SetValue(e >> 1, (int64_t)((hi << 32) | lo));', 'per core once（建表）'),
    ('s2_ix', 'if (e < (uint32_t)NB) { ix.SetValue(e, e * st); }', 'per core once（建表）'),
    ('s3_qy0h', 'qy0.SetValue((uint32_t)q, RadiusHalf2Float(yh[0]));', 'per query once（fp16 y 平面）'),
    ('s4_qy1h', 'qy1.SetValue((uint32_t)q, RadiusHalf2Float(yh[1]));', 'per query once（fp16 y 平面）'),
    ('s5_qy0f', 'qy0.SetValue((uint32_t)q, yf[0]);', 'per query once（fp32 y 平面）'),
    ('s6_qy1f', 'qy1.SetValue((uint32_t)q, yf[1]);', 'per query once（fp32 y 平面）'),
    ('s7_c0far', 'c0.SetValue(e, GRID_FAR);', 'per (core,block)（初始化）'),
    ('s8_c1far', 'c1.SetValue(e, GRID_FAR);', 'per (core,block)（初始化）'),
    ('s9_poolc', 'poolc.SetValue((uint32_t)pos, (int32_t)(nbase + (int64_t)li));', 'per hit（写入候选）'),
    ('s10_jm', 'jm.SetValue((uint32_t)((uint32_t)qq * (MST >> 2) + nbi),', 'per (query,block)'),
]

DECL2 = RS.DECL + ''.join(
    'static long long g_c_%s = 0;\n' % n for n, _, _ in GET_SITES + SET_SITES) + (
    'static long long g_t4 = 0;\n'
    'static long long g_k32 = 0;\n'
    'static long long g_qsum = 0;\n'
    'static long long g_get_t4 = 0;\n'
    'static long long g_set_clean = 0;\n'
    'static long long g_get_clean = 0;\n'
    'static long long g_set_t4 = 0;\n'
    # ---- 早退/密度探针（C6_EARLYEXIT 用）----
    'static long long g_hh[33] = {0};\n'
    'static long long g_hsum = 0;\n'
    'static long long g_hmax = 0;\n'
    'static long long g_nhsum = 0;\n'
    'static long long g_nhmax = 0;\n'
    'namespace { struct CT4Zone { CT4Zone() { __atomic_fetch_add(&g_t4, 1, __ATOMIC_RELAXED);'
    ' ++g_zt4; } ~CT4Zone() { --g_zt4; } }; }\n'
)
# 每查询命中数直方图 + 候选数(nh)统计：插在块循环结束之后、段末整行装配之前
ANCH_HH = ('            // ================= [v2063 · 本包唯一变量] 段末整行装配：'
           '池 -> 压实 -> Cast(int64) -> 行 =========')
NEW_HH = ('            { for (int64_t qh = 0; qh < cnq; ++qh) {'
          ' int32_t vv = cntA[qh]; if (vv < 0) { vv = 0; } if (vv > 32) { vv = 32; }'
          ' __atomic_fetch_add(&g_hh[vv], 1, __ATOMIC_RELAXED);'
          ' __atomic_fetch_add(&g_hsum, (long long)vv, __ATOMIC_RELAXED);'
          ' if ((long long)vv > g_hmax) { g_hmax = (long long)vv; } } }\n' + ANCH_HH)
# 候选数 nh 的分布：插在 --remain 那一行后面
ANCH_NH = '                        cntA[qq] += (int32_t)pos;'
NEW_NH = ('                        cntA[qq] += (int32_t)pos;\n'
          '                        __atomic_fetch_add(&g_nhsum, (long long)nh, __ATOMIC_RELAXED);\n'
          '                        if ((long long)nh > g_nhmax) { g_nhmax = (long long)nh; }')
# g_zt4 必须是 thread_local（40 核伪并发）
DECL2 = DECL2.replace('static long long g_t4 = 0;',
                      'static thread_local int g_zt4 = 0;\nstatic thread_local int g_zcast = 0;\nnamespace { struct CT4CastZ { CT4CastZ() { ++g_zcast; } ~CT4CastZ() { --g_zcast; } }; }\nstatic long long g_t4 = 0;')

DUMP2 = RS.DUMP + (
    '\nnamespace { struct CT4Cen { ~CT4Cen() {\n'
    '    fprintf(stderr, "CEN t4=%lld k32=%lld qsum=%lld get_t4=%lld set_t4=%lld'
    ' get_clean=%lld set_clean=%lld'
    ' shim_get=%lld shim_set=%lld shim_vec=%lld'
    ' gath=%lld gmsk=%lld cmp=%lld bar=%lld sf=%lld wait=%lld dcc=%lld dc=%lld cvi=%lld'
    ' &s=%s\\n",\n'
    '        g_t4, g_k32, g_qsum, g_get_t4, g_set_t4, g_get_clean, g_set_clean,\n'
    '        AscendC::g_n_get, AscendC::g_n_set, AscendC::g_n_vec,\n'
    '        AscendC::g_n_gath, AscendC::g_n_gmsk, AscendC::g_n_cmp, AscendC::g_n_bar,\n'
    '        AscendC::g_n_sf, AscendC::g_n_wait, AscendC::g_n_dcc, AscendC::g_n_dc,\n'
    '        AscendC::g_n_cvi, SITEPRINT);\n'
    '} } g_ct4cen; }\n'
)

# 命中数直方图一行（33 桶 + 三个统计量）
_HH_FMT = ''.join(' h%d=%%lld' % i for i in range(33))
_HH_ARG = ', '.join('g_hh[%d]' % i for i in range(33))
DUMP2 = DUMP2 + (
    '\nnamespace { struct CT4HH { ~CT4HH() {\n'
    '    fprintf(stderr, "HH' + _HH_FMT +
    ' hsum=%lld hmax=%lld nhsum=%lld nhmax=%lld\\n",\n'
    '        ' + _HH_ARG + ', g_hsum, g_hmax, g_nhsum, g_nhmax);\n'
    '} } g_ct4hh; }\n'
)

ANCH_T4 = 'if (RadiusTile4Scan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
NEW_T4 = '__atomic_fetch_add(&g_t4, 1, __ATOMIC_RELAXED);\n        ' + ANCH_T4
ANCH_NQ = ('        const int64_t nq = qs1 - qs0;\n'
           '        const int64_t NB = (int64_t)GrdChunk<DD>::NB;   // 2048')
NEW_NQ = ('        const int64_t nq = qs1 - qs0;\n'
          '        CT4Zone _t4z;\n'
          '        __atomic_fetch_add(&g_qsum, (long long)nq, __ATOMIC_RELAXED);\n'
          '        const int64_t NB = (int64_t)GrdChunk<DD>::NB;   // 2048')
ANCH_K32 = 'if (kk > 32) { return false; }'

SHIM_GET_OLD = 'T GetValue(uint32_t i) const { ++g_n_get; return p[i]; }'
SHIM_GET_NEW = ('T GetValue(uint32_t i) const { __atomic_fetch_add(&g_n_get, 1, __ATOMIC_RELAXED);'
                ' if (!g_zcast) { __atomic_fetch_add(&g_get_clean, 1, __ATOMIC_RELAXED); }'
                ' if (g_zt4 && !g_zcast) { __atomic_fetch_add(&g_get_t4, 1, __ATOMIC_RELAXED); } return p[i]; }')
SHIM_SET_OLD = 'void SetValue(uint32_t i, T v) { ++g_n_set; p[i] = v; }'
SHIM_SET_NEW = ('void SetValue(uint32_t i, T v) { __atomic_fetch_add(&g_n_set, 1, __ATOMIC_RELAXED);'
                ' if (!g_zcast) { __atomic_fetch_add(&g_set_clean, 1, __ATOMIC_RELAXED); }'
                ' if (g_zt4 && !g_zcast) { __atomic_fetch_add(&g_set_t4, 1, __ATOMIC_RELAXED); } p[i] = v; }')

# ---- 返回地址归因模式（`--ra`）：把 Tile4 体内每一次标量访问记到调用点地址 ----
RA_DECL = (
    'static unsigned long long g_ra_a[1024];\n'
    'static long long g_ra_c[1024];\n'
    'static int g_ra_n = 0;\n'
    'static void g_ra_add(unsigned long long aa) {\n'
    '    const int n = __atomic_load_n(&g_ra_n, __ATOMIC_RELAXED);\n'
    '    for (int i = 0; i < n; ++i) {\n'
    '        if (g_ra_a[i] == aa) { __atomic_fetch_add(&g_ra_c[i], 1, __ATOMIC_RELAXED); return; }\n'
    '    }\n'
    '    if (n < 1024) { g_ra_a[n] = aa; g_ra_c[n] = 1; __atomic_store_n(&g_ra_n, n + 1, __ATOMIC_RELAXED); }\n'
    '}\n'
)
RA_DUMP = ('\nnamespace { struct CRaDump { ~CRaDump() {\n'
           '    const int n = __atomic_load_n(&g_ra_n, __ATOMIC_RELAXED);\n'
           '    for (int i = 0; i < n; ++i) { fprintf(stderr, "RA %p %lld\\n",'
           ' (void *)g_ra_a[i], g_ra_c[i]); }\n'
           '} } g_cradump; }\n')
SHIM_GET_RA = ('T GetValue(uint32_t i) const { __atomic_fetch_add(&g_n_get, 1, __ATOMIC_RELAXED);'
               ' if (g_zt4 && !g_zcast) { g_ra_add((unsigned long long)(size_t)__builtin_return_address(0)); } return p[i]; }')
SHIM_SET_RA = ('void SetValue(uint32_t i, T v) { __atomic_fetch_add(&g_n_set, 1, __ATOMIC_RELAXED);'
               ' if (g_zt4 && !g_zcast) { g_ra_add((unsigned long long)(size_t)__builtin_return_address(0)); } p[i] = v; }')

MYFIX = [(
    '    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xbuf.data());\n'
    '    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.ybuf.data());',
    '    static std::vector<uint8_t> xalb, yalb;\n'
    '    auto cyalign = [](const std::vector<uint8_t> &s, std::vector<uint8_t> &d)'
    ' -> __gm__ uint8_t * {\n'
    '        d.assign(s.size() + 32u, 0);\n'
    '        const uintptr_t u = (uintptr_t)d.data();\n'
    '        const size_t off = (size_t)(((32u - (uint32_t)(u & 31u)) & 31u));\n'
    '        for (size_t i = 0; i < s.size(); ++i) { d[off + i] = s[i]; }\n'
    '        return reinterpret_cast<__gm__ uint8_t *>(d.data() + off);\n'
    '    };\n'
    '    __gm__ uint8_t *xp = cyalign(c.xbuf, xalb);\n'
    '    __gm__ uint8_t *yp = cyalign(c.ybuf, yalb);')]


def build_exe(pkg, ra=False, nb512=False):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in list(RS.DRVFIX) + MYFIX:
        assert drv.count(old) == 1, 'DRVFIX 锚点: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))

    CAST_RAW = [('inline void Cast(LocalTensor<int64_t> dst, const LocalTensor<int32_t> &src, RoundMode, int32_t count)\n{\n', 'CT4CastZ _cz;\n'), ('inline void Cast(LocalTensor<int32_t> dst, const LocalTensor<float> &src, RoundMode, int32_t count)\n{\n', 'CT4CastZ _cz;\n')]

    for _sig, _ins in CAST_RAW:
        c = core.count(_sig)
        assert c == 1, 'Cast 模拟体锚点命中 %d 次: %s' % (c, _sig[:60])
        core = core.replace(_sig, _sig + '    ' + _ins)

    def instr(txt, sites):
        for nm, old, _ in sites:
            c = txt.count(old)
            assert c == 1, '站点 [%s] 命中 %d 次: %s' % (nm, c, old[:70])
            pf = '__atomic_fetch_add(&g_c_%s, 1, __ATOMIC_RELAXED); ' % nm
            cut = None
            for pre in ('if (e < (uint32_t)NB) { ', 'if (((uint32_t)r & 1u) == 0u) { '):
                if old.startswith(pre):
                    cut = pre
            new = (cut + pf + old[len(cut):]) if cut else (pf + old)
            txt = txt.replace(old, new)
        return txt
    # 只在 `RadiusTile4Scan` 函数体内插桩（同段代码在 `RadiusGridScan` 里还有一份）
    i = core.find('__aicore__ __attribute__((noinline)) bool RadiusTile4Scan')
    assert i > 0, '找不到 RadiusTile4Scan 定义'
    j = core.find('\n__aicore__ ', i + 64)
    assert j > i, '找不到 RadiusTile4Scan 之后的函数边界'
    head = instr(core[:i], [s for s in GET_SITES if s[0] in ('g4_d2i', 'g5_c0', 'g6_c1')])
    body = instr(core[i:j], [s for s in GET_SITES + SET_SITES
                             if s[0] not in ('g4_d2i', 'g5_c0', 'g6_c1')])
    tail = core[j:]
    for nm, old, new in (('qsum', ANCH_NQ, NEW_NQ), ('hh', ANCH_HH, NEW_HH),
                         ('nh', ANCH_NH, NEW_NH)):
        c = body.count(old)
        assert c == 1, '[%s] 锚点命中 %d 次' % (nm, c)
        body = body.replace(old, new)
    assert body.count(ANCH_K32) == 1
    body = body.replace(ANCH_K32, '__atomic_fetch_add(&g_k32, 1, __ATOMIC_RELAXED); ' + ANCH_K32)
    if nb512:
        # 只改 Tile4 函数体内的 NB 常量（L1272），模拟 L822-823 那条 c6 档门
        assert body.count('(int64_t)GrdChunk<DD>::NB') == 1, 'NB 锚点在 Tile4 体内不唯一'
        body = body.replace('(int64_t)GrdChunk<DD>::NB', '(int64_t)512')
    core = head + body + tail
    # `t4` 锚点（路由调用点）在 `RadiusRunRange` 里，必然在 Tile4 函数体之外
    c = core.count(ANCH_T4)
    assert c == 1, '[t4] 路由锚点命中 %d 次' % c
    core = core.replace(ANCH_T4, NEW_T4)
    shim = RS.SHIMBASE
    reps = ((SHIM_GET_OLD, SHIM_GET_RA), (SHIM_SET_OLD, SHIM_SET_RA)) if ra else \
           ((SHIM_GET_OLD, SHIM_GET_NEW), (SHIM_SET_OLD, SHIM_SET_NEW))
    for old, new in reps:
        assert shim.count(old) == 1, 'shim 计数器锚点命中 %d 次' % shim.count(old)
        shim = shim.replace(old, new)
    siteprint = ' '.join('%s=%%lld' % n for n, _, _ in GET_SITES + SET_SITES)
    siteargs = ', '.join('g_c_%s' % n for n, _, _ in GET_SITES + SET_SITES)
    DUMP3 = DUMP2.replace('&s=%s\\n",', '&s=' + siteprint + '\\n",').replace(
        'SITEPRINT', siteargs)
    parts = [
        '// auto (build/c6own/t4_get_census.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL2 + (RA_DECL if ra else ''), ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', shim, RS.SHIMTXT,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + DUMP3 + (RA_DUMP if ra else ''),
    ]
    tag = ('_ra_' if ra else '_cen_') + pkg
    tu = os.path.join(RS.OUTD, '_tu%s.cpp' % tag)
    exe = os.path.join(RS.OUTD, '_%s.exe' % tag)
    os.makedirs(RS.OUTD, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    t0 = time.monotonic()
    flags = ['-O1', '-g', '-fno-inline', '-no-pie'] if ra else ['-O2']
    p = subprocess.run([ab.GXX] + flags + ['-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败')
    return exe, time.monotonic() - t0


CASES = [
    ('c6-f32-k32',    1960, 15232, 2, 32, 6.0, 'f32', 0, False),   # 判题 c6 形状（r=6 我方夹具）
    ('c6-f32-r30',    1960, 15232, 2, 32, 30.0, 'f32', 0, False),  # 找"填满 32 槽"要多大的 r
    ('c6-f32-r100',   1960, 15232, 2, 32, 100.0, 'f32', 0, False),  # 高密度档（应顶到 kk=32 上限）
    ('c6-f16-k32',    1960, 15232, 2, 32, 6.0, 'f16', 0, False),   # 同形状 fp16
    # ---- 真形状（lead 2026-12-04 驳回后重做）：c3 m=346 < 512 ⇒ host csr_shaped=0 ⇒ USE_CSR=0 ⇒ 落 Tile4 ----
    ('c3-f16-k32',   16540,   346, 2, 32, 6.0, 'f16', 0, False),   # 真 c3（提案 k=32，能进 Tile4 的那档）
    ('c3-f16-k64',   16540,   346, 2, 64, 6.0, 'f16', 0, False),   # 真 c3（k=64：撞 Tile4 L1295 `kk>32`）
    ('c3-f32-k32',   16540,   346, 2, 32, 6.0, 'f32', 0, False),   # 真 c3 fp32（判题 c3 fp16=1，此格仅作对照）
    ('c4-f32-k64',   15350,  7585, 2, 64, 6.0, 'f32', 0, False),   # 真 c4（m=7585 ≥ 512 ⇒ csr_shaped 开门）
]


def main_ra():
    """返回地址归因：Tile4 体内每一次标量访问 -> 函数 + 文件:行号。"""
    exe, cdt = build_exe(PKG, ra=True)
    print('=' * 122)
    print('[t4_get_census --ra] %s   bn=%d   编译 %.1f s（-O1 -g -fno-inline -no-pie）' % (PKG, BN, cdt))
    print('=' * 122)
    name, n, m, d, k, r, dt, ign, same = CASES[0]
    c = ab.case_of(name, n, m, d, k, r, ign=False, dtype=dt,
                   seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                   same=False, bx=1, by=1, half=400)[1]
    out = os.path.join(RS.OUTD, 'ra_%s_%s.txt' % (PKG, name))
    raw, err = ab.run(exe, c, out, BN)
    if raw is None:
        raise SystemExit('CRASH %s' % (err or '')[-300:])
    ok, msg, det = RS.cmp_gold(raw, c)
    print('语义: ' + ('PASS' if ok else ('FAIL ' + str(msg) + ' ' + str(det))))
    pairs = []
    for ln in (err or '').split('\n'):
        if ln.startswith('RA '):
            _, a, cnt = ln.split()
            pairs.append((int(a, 16), int(cnt)))
    tot = sum(v for _, v in pairs)
    print('返回地址条目 %d，合计 %d 次' % (len(pairs), tot))
    if not pairs:
        raise SystemExit('无 RA 样本')
    import shutil
    a2l = shutil.which('addr2line') or r'C:\mingw64\bin\addr2line.exe'
    args = [a2l, '-f', '-C', '-e', exe] + ['0x%x' % a for a, _ in pairs]
    pr = subprocess.run(args, capture_output=True, text=True, encoding='utf-8', errors='replace')
    lines = [l.strip() for l in (pr.stdout or '').split('\n')]
    agg = {}
    for i, (a, cnt) in enumerate(pairs):
        fn = lines[2 * i] if 2 * i < len(lines) else '?'
        loc = lines[2 * i + 1] if 2 * i + 1 < len(lines) else '?'
        key = (fn, loc)
        v = agg.get(key, 0)
        agg[key] = v + cnt
    print('')
    print('%-62s %-42s %-10s %-8s' % ('函数', '文件:行', '次数', '占体内'))
    for (fn, loc), v in sorted(agg.items(), key=lambda kv: -kv[1])[:16]:
        print('%-62s %-42s %-10d %6.2f%%' % (fn[:62], loc[-42:], v, 100.0 * v / tot))


def main():
    exe, cdt = build_exe(PKG, nb512=NB512)
    print('=' * 132)
    print('[t4_get_census] %s   bn=%d   NB512=%s   编译 %.1f s' % (PKG, BN, NB512, cdt))
    print('=' * 132)
    for (name, n, m, d, k, r, dt, ign, same) in CASES:
        c = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                       seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                       same=same, bx=1, by=1, half=400)[1]
        out = os.path.join(RS.OUTD, 'cen_%s_%s.txt' % (PKG, name))
        t0 = time.monotonic()
        raw, err = ab.run(exe, c, out, BN)
        rd = time.monotonic() - t0
        if raw is None:
            print('%-13s CRASH %s' % (name, (err or '')[-200:]))
            continue
        ok, msg, det = RS.cmp_gold(raw, c)
        st = RS.parse_all(err)
        for ln in (err or '').split('\n'):
            if ln.startswith('CEN ') or ln.startswith('HH '):
                for it in ln[4:].split():
                    kv = it.split('=', 1)
                    if len(kv) == 2:
                        try:
                            st[kv[0]] = int(kv[1])
                        except ValueError:
                            pass
        g = lambda key: st.get(key, 0)  # noqa: E731
        gsum = sum(g(nm) for nm, _, _ in GET_SITES)
        ssum = sum(g(nm) for nm, _, _ in SET_SITES)
        print('')
        print('--- %s  n=%d m=%d k=%d %s   %s   %.1fs' % (
            name, n, m, k, dt, 'PASS' if ok else ('FAIL: %s %s' % (msg, det)), rd))
        print('    臂: t4=%d  k32(到达L1295)=%d  csrok=%d  csrno=%d  Σnq=%d/%d' % (
            g('t4'), g('k32'), g('csrok'), g('csrno'), g('qsum'), m))
        print('    Tile4 体内: get=%d  set=%d    全 run(含 shim 模拟): get=%d  set=%d  vec=%d' % (
            g('get_t4'), g('set_t4'), g('shim_get'), g('shim_set'), g('shim_vec')))
        print('    剔除本地 Cast 模拟后的全 run: get=%d  set=%d   （其中 Tile4 份额 %.1f%% / %.1f%%）' % (
            g('get_clean'), g('set_clean'),
            100.0 * g('get_t4') / max(1, g('get_clean')),
            100.0 * g('set_t4') / max(1, g('set_clean'))))
        print('    闭合: Σget站点=%d (残差 %d)   Σset站点=%d (残差 %d)' % (
            gsum, g('get_t4') - gsum, ssum, g('set_t4') - ssum))
        ncore, nq = BN, max(1, m // BN)
        frame = float(nq * C6FRAME)
        # ---- 每查询 op 账（全 run 口径，含 Tile4 以外的准备阶段） ----
        qtot = max(1, g('qsum'))
        vops = (g('shim_vec') + g('gath') + g('gmsk') + g('cmp') + g('cvi'))
        print('    每查询 op 账（全 run / Σnq=%d）：vec=%d gath=%d gmsk=%d cmp=%d cvi=%d'
              '  ⇒ 向量 op 合计 %d = %.2f/查询' % (
                  qtot, g('shim_vec'), g('gath'), g('gmsk'), g('cmp'), g('cvi'),
                  vops, float(vops) / qtot))
        print('    同步侧：bar=%d sf=%d wait=%d ⇒ %.2f 屏障/查询    DMA：dcc=%d dc=%d 元素'
              % (g('bar'), g('sf'), g('wait'), float(g('bar')) / qtot,
                 g('dcc'), g('dc')))
        if g('qsum'):
            nl = -(-n // 2048) if n else 1
            print('    lane 账：n=%d ⇒ nblk=%d，向量 op %.2f 条/查询 = %.2f 条/(查询·块)；'
                  '峰值价 %.0f cycle/查询（%.0f%% 帧），有效价 %.4f cycle/lane/op'
                  % (n, nl, float(vops) / qtot, float(vops) / qtot / max(1, nl),
                     float(vops) / qtot * 2048 * 0.0156 / max(1, nq),
                     100.0 * (float(vops) / qtot * 2048 * 0.0156 / max(1, nq)) / C6FRAME,
                     C6FRAME / (float(vops) / qtot * n)))
        # ---- 早退/密度：每查询命中数的直方图 ----
        if g('hsum') or g('h0'):
            hh = [g('h%d' % i) for i in range(33)]
            tot_q = sum(hh)
            if tot_q:
                def pct(lo, hi):
                    return 100.0 * sum(hh[lo:hi + 1]) / tot_q
                med = next(i for i in range(33) if sum(hh[:i + 1]) * 2 >= tot_q)
                p90 = next(i for i in range(33) if sum(hh[:i + 1]) >= 0.9 * tot_q)
                print('    命中数直方图：Σ查询=%d  Σ命中=%d  均值=%.2f  中位=%d  p90=%d  max=%d'
                      '  填满32的查询=%d (%.2f%%)'
                      % (tot_q, g('hsum'), float(g('hsum')) / tot_q, med, p90,
                         g('hmax'), hh[32], 100.0 * hh[32] / tot_q))
                print('    分布桶：0:%.1f%% 1:%.1f%% 2:%.1f%% 3~5:%.1f%% 6~31:%.1f%% 32:%.2f%%'
                      '   ⇒ 单查询命中率 = %.4f%%（分母 n=%d）'
                      % (pct(0, 0), pct(1, 1), pct(2, 2), pct(3, 5), pct(6, 31), pct(32, 32),
                         100.0 * float(g('hsum')) / tot_q / max(1, n), n))
            if g('nhsum'):
                nq_blk = g('qsum') * max(1, -(-n // 2048))
                print('    候选数 nh（过向量比较、未截断）：Σ=%d 均值=%.2f/(查询·块) max=%d'
                      % (g('nhsum'), float(g('nhsum')) / max(1, nq_blk), g('nhmax')))
                print('    两个量必须分开：每查询命中 %.2f 个点（占 n 的 %.4f%%）；'
                      '每点被 %.2f 条查询命中' % (float(g('hsum')) / tot_q,
                                                 100.0 * float(g('hsum')) / tot_q / max(1, n),
                                                 float(g('hsum')) / max(1, n)))
        print('    %-9s %-10s %-10s %-8s %-9s' % ('bin', 'count', 'count/core', 'cycle/core', '%frame(c6)'))
        for nm, _, mult in GET_SITES + SET_SITES:
            v = g(nm)
            if v == 0:
                continue
            cc = v * UBSC / ncore
            print('    %-9s %-10d %-10.1f %-8.1f %-9.2f   %s' % (
                nm, v, v / ncore, cc, 100.0 * cc / frame, mult))
        for lab, v in (('TILE4get', g('get_t4')), ('TILE4set', g('set_t4')),
                       ('OUTget', g('shim_get') - g('get_t4')),
                       ('OUTset', g('shim_set') - g('set_t4'))):
            cc = v * UBSC / ncore
            print('    %-9s %-10d %-10.1f %-8.1f %-9.2f' % (
                lab, v, v / ncore, cc, 100.0 * cc / frame))


if __name__ == '__main__':
    if '--ra' in sys.argv:
        main_ra()
    else:
        main()
