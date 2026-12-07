# -*- coding: utf-8 -*-
"""c4（`RadiusGlobalCSR<2,false>`）的**只读**形状/路由探针 —— 只插桩、不改任何 `ops/radius/` 文件。

目的：把 c4 的周期分解从"读代码猜"变成"实测计数 × 权威单价"：
  * 每核 `npt`（本核点数）/ `nq`（本核查询数）/ 格数 / 每格 `qn` / `al64` / `real`；
  * 路由命中：`cidCache` / `myf` / `spOK` / `postS` / `soaBase0` / `soaBase` / `soaOK` / `useHalo`；
  * SoA 快路的批量数 `batch`、`Σnb`、`GatherMask` 调用数、`Σnh`（命中总数）；
  * 排序链：`RadiusSortPoolG` 次数（rs.INJ 的 `poolg`）+ shim 的 `sort32/mrg/spairs/mpairs`。

用法：`python -B build/c4_deep/probe.py`（先小形状自检，再判题近似形状）
"""
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as rs  # noqa: E402

PKG = 'v2268-c2rev-c4soa'

# --------------------------------------------------------------------------
# ① 计数器声明
# --------------------------------------------------------------------------
rs.DECL += (
    'static long long g_c4_blocks = 0;   // 进 RadiusGlobalCSR 的核数（cidCache 判据点）\n'
    'static long long g_c4_npt = 0;      // Σ 本核点数\n'
    'static long long g_c4_nq = 0;       // Σ 本核查询数\n'
    'static long long g_c4_cidc = 0;     // cidCache == true 的核数\n'
    'static long long g_c4_myf = 0;      // myf == true 的核数（机制 A-b 写游标折叠）\n'
    'static long long g_c4_gxy = 0;      // Σ gx*gy（格数 C）\n'
    'static long long g_c4_cells = 0;    // Σ 本核负责的格数\n'
    'static long long g_c4_qnsum = 0;    // Σ qn（= 总查询数，用于校验 Σnq == m）\n'
    'static long long g_c4_al64sum = 0;  // Σ al64\n'
    'static long long g_c4_realsum = 0;  // Σ real（池内真点数）\n'
    'static long long g_c4_spokc = 0;    // spOK == true 的格数\n'
    'static long long g_c4_posts = 0;    // postS == true 的格数\n'
    'static long long g_c4_halo = 0;     // useHalo == true 的格数\n'
    'static long long g_c4_soa0 = 0;     // soaBase0（未含坡道自检）\n'
    'static long long g_c4_soab = 0;     // soaBase（含坡道自检）\n'
    'static long long g_c4_soa = 0;      // soaOK（真正走 SoA 快路的格数）\n'
    'static long long g_c4_batch = 0;    // SoA 每批 8 查询的批数\n'
    'static long long g_c4_nbs = 0;      // Σ nb（SoA 批内查询数）\n'
    'static long long g_c4_gm = 0;       // SoA 内 GatherMask 调用数\n'
    'static long long g_c4_nhsum = 0;    // Σ nh（本探针不采，恒 0）\n'
    'static long long g_c4_G = 0;        // 选中的网格边 Gs\n'
    'static long long g_c4_C = 0;        // 选中的格数上界 Cp\n'
    'static long long g_c4_span = 0;     // Σ_d (gmx-gmn)*0.5（int 截断；DD=2 ⇒ 直接是边长）\n'
)

rs.DUMP = rs.DUMP + (
    '\nnamespace { struct C4Dump { ~C4Dump() {\n'
    '    fprintf(stderr, "ST2 blocks=%lld npt=%lld nq=%lld cidc=%lld myf=%lld gxy=%lld "\n'
    '        "cells=%lld qnsum=%lld al64sum=%lld realsum=%lld spok=%lld posts=%lld halo=%lld "\n'
    '        "soa0=%lld soab=%lld soa=%lld batch=%lld nbs=%lld gm=%lld nhsum=%lld "\n'
    '        "G=%lld C=%lld span=%lld\\n",\n'
    '        g_c4_blocks, g_c4_npt, g_c4_nq, g_c4_cidc, g_c4_myf, g_c4_gxy,\n'
    '        g_c4_cells, g_c4_qnsum, g_c4_al64sum, g_c4_realsum, g_c4_spokc, g_c4_posts,\n'
    '        g_c4_halo, g_c4_soa0, g_c4_soab, g_c4_soa, g_c4_batch, g_c4_nbs, g_c4_gm, g_c4_nhsum,\n'
    '        g_c4_G, g_c4_C, g_c4_span);\n'
    '} } g_c4_dump; }\n'
)

# --------------------------------------------------------------------------
# ② 插桩（全部用"同一条语句前后缀"注入，不新增行 ⇒ 行号/语义零位移）
#    注意：本表必须排在 `rs.INJ` **之前**应用，因为 rs.INJ 有一条锚点落在
#    `RadiusSortPoolG<DD>(u, spPbase, ...)`；这里不碰那一行，顺序其实无碍，
#    但仍按"先我们的、后 run_suite 的"拼，保证 rs.INJ 的 count==1 断言照旧成立。
# --------------------------------------------------------------------------
rs.INJ = [
    # 核级形状：npt / nq / cidCache
    ('const bool cidCache = (npt + nq <= (int64_t)((int32_t)RadiusCsrUB<DD>::pcap - cidBase));',
     'const bool cidCache = (npt + nq <= (int64_t)((int32_t)RadiusCsrUB<DD>::pcap - cidBase));\n'
     '    { __atomic_fetch_add(&g_c4_blocks, 1, __ATOMIC_RELAXED);\n'
     '      __atomic_fetch_add(&g_c4_npt, (long long)npt, __ATOMIC_RELAXED);\n'
     '      __atomic_fetch_add(&g_c4_nq, (long long)nq, __ATOMIC_RELAXED);\n'
     '      if (cidCache) { __atomic_fetch_add(&g_c4_cidc, 1, __ATOMIC_RELAXED); } }'),
    # 格网格
    ('const int32_t gx = gn[0], gy = gn[1], gz = gn[2];',
     'const int32_t gx = gn[0], gy = gn[1], gz = gn[2];\n'
     '    { __atomic_fetch_add(&g_c4_gxy, (long long)(gx * gy), __ATOMIC_RELAXED); }'),
    # 机制 A-b
    ('const bool myf = (c4f || ((DD == 3) || ((DD == 2) && FP16))) && (!useHalo) && (!kW);',
     'const bool myf = (c4f || ((DD == 3) || ((DD == 2) && FP16))) && (!useHalo) && (!kW);\n'
     '    { if (myf) { __atomic_fetch_add(&g_c4_myf, 1, __ATOMIC_RELAXED); } }'),
    # 每格：qn
    ('const int32_t qn  = qHi - qLo;',
     'const int32_t qn  = qHi - qLo;\n'
     '            { __atomic_fetch_add(&g_c4_cells, 1, __ATOMIC_RELAXED);\n'
     '              __atomic_fetch_add(&g_c4_qnsum, (long long)qn, __ATOMIC_RELAXED); }'),
    # 每格：al64 / real
    ('const int32_t al64 = (used + 63) & ~63;',
     'const int32_t al64 = (used + 63) & ~63;\n'
     '            { __atomic_fetch_add(&g_c4_al64sum, (long long)al64, __ATOMIC_RELAXED);\n'
     '              __atomic_fetch_add(&g_c4_realsum, (long long)used, __ATOMIC_RELAXED); }'),
    # 每格：spOK / postS / useHalo
    ('const bool postS = spOK && (!useHalo) && (((DD) == 3) ? (qn <= 16) : (qn <= 8));',
     'const bool postS = spOK && (!useHalo) && (((DD) == 3) ? (qn <= 16) : (qn <= 8));\n'
     '        { if (spOK) { __atomic_fetch_add(&g_c4_spokc, 1, __ATOMIC_RELAXED); }\n'
     '          if (postS) { __atomic_fetch_add(&g_c4_posts, 1, __ATOMIC_RELAXED); }\n'
     '          if (useHalo) { __atomic_fetch_add(&g_c4_halo, 1, __ATOMIC_RELAXED); } }'),
    # 每格：soaBase0 / soaBase / soaOK
    ('const bool soaOK = soaBase && (!postS);',
     'const bool soaOK = soaBase && (!postS);\n'
     '            { if (soaBase0) { __atomic_fetch_add(&g_c4_soa0, 1, __ATOMIC_RELAXED); }\n'
     '              if (soaBase) { __atomic_fetch_add(&g_c4_soab, 1, __ATOMIC_RELAXED); }\n'
     '              if (soaOK) { __atomic_fetch_add(&g_c4_soa, 1, __ATOMIC_RELAXED); } }'),
    # SoA：每批 8 查询
    ('const uint32_t w = (uint32_t)(nb * 256);',
     '{ __atomic_fetch_add(&g_c4_batch, 1, __ATOMIC_RELAXED);\n'
     '  __atomic_fetch_add(&g_c4_nbs, (long long)nb, __ATOMIC_RELAXED); }\n'
     '                        const uint32_t w = (uint32_t)(nb * 256);'),
    # SoA：GatherMask 次数
    ('GatherMask(ddI[(uint32_t)(tq * 256)], u.ppj.template ReinterpretCast<int32_t>(),',
     '{ __atomic_fetch_add(&g_c4_gm, 1, __ATOMIC_RELAXED); }\n'
     '                            GatherMask(ddI[(uint32_t)(tq * 256)], u.ppj.template ReinterpretCast<int32_t>(),'),
    ('RadiusProbeHook(15, C);',
     '{ __atomic_fetch_add(&g_c4_G, (long long)G, __ATOMIC_RELAXED);\n'
     '  __atomic_fetch_add(&g_c4_C, (long long)C, __ATOMIC_RELAXED); }\n'
     '    RadiusProbeHook(15, C);'),
    ('const float span = gmx[d] - gmn[d];',
     'const float span = gmx[d] - gmn[d];\n'
     '        { __atomic_fetch_add(&g_c4_span, (long long)(span * 0.5f), __ATOMIC_RELAXED); }'),
    # 注：`nhx`/`cnt` 那两行在源码里各出现 2 次（SoA 尾与旧路尾同形）⇒ build_exe 的
    #     count==1 断言过不去，故不插 Σnh；命中数由 `Σnh = h·Σnq`（h 由形状算）另行估计。
] + rs.INJ


CASES = [
    # 小形状自检：与 run_suite 的 `csr-c4-d2k64-f32` 同族（m=512 ⇒ qn≈0~1）
    ('c4-small-m512', dict(n=16385, m=512, d=2, k=64, r=6.0, half=400)),
    # 判题近似：n 落在 c4 分箱 [16384, 24576)，m/C ≈ 24（代码 L5161 明写 c4 `qn = 24`）
    ('c4-judgeish', dict(n=20480, m=24576, d=2, k=64, r=6.0, half=125)),
    # 同一 m，但格内密度更低（half=400 ⇒ 点铺得更开，al 小）
    ('c4-sparse', dict(n=20480, m=24576, d=2, k=64, r=6.0, half=400)),
    # 真判题密度：cloud 的 half = 单轴 span（实测 124/轴 @half=125）⇒ half=250 才是
    #   span/r = 41.7、h = n·πr²/span² = 37（与文档 h=37 / k=64 同档，h < k ⇒ 不截断）
    ('c4-judgehz', dict(n=20480, m=24576, d=2, k=64, r=6.0, half=250)),
]


def main():
    path = os.path.join(ROOT, 'build', 'c4_deep', '_probe.txt')
    out = io.open(path, 'w', encoding='utf-8', newline='\n')
    exe, cdt = rs.build_exe(PKG, '_c4p')
    out.write('包 %s 编译 OK %.2f s -> %s\n' % (PKG, cdt, os.path.basename(exe)))
    out.write('=' * 100 + '\n')
    try:
        pick = sys.argv[1] if len(sys.argv) > 1 else ''
        for name, kw in CASES:
            if pick and pick not in name:
                continue
            _, case = rs.ab.case_of(name, kw['n'], kw['m'], kw['d'], kw['k'], kw['r'],
                                    ign=False, dtype='f32', seed=7, nohit=False,
                                    same=False, bx=1, by=1, half=kw['half'])
            for bn in (40,):
                op = os.path.join(rs.OUTD, 'c4p_%s_b%d.txt' % (name, bn))
                raw, err = rs.ab.run(exe, case, op, bn)
                st = rs.parse_all(err or '')
                gok, gmsg, _ = rs.cmp_gold(raw, case) if raw is not None else (False, 'CRASH', '')
                out.write('---- %-14s n=%-6d m=%-6d half=%-4d bn=%d golden=%s\n'
                          % (name, kw['n'], kw['m'], kw['half'], bn, 'OK' if gok else gmsg))
                for k in ('blocks', 'npt', 'nq', 'cidc', 'myf', 'gxy', 'cells', 'qnsum',
                          'al64sum', 'realsum', 'spok', 'posts', 'halo', 'soa0', 'soab',
                          'soa', 'batch', 'nbs', 'gm', 'nhsum',
                          'sort32', 'spairs', 'mrg', 'mpairs', 'calib', 'spcal', 'poolg', 'qsarm',
                          'csrok', 'csrno'):
                    st.setdefault(k, 0)
                cells = st['cells'] or 1
                out.write('  blocks=%d/%d(核)  npt=%d (%.1f/核)  nq=%d (%.1f/核)  cidCache=%d  myf=%d  gxy=%d(格)\n'
                          % (st['blocks'], bn, st['npt'], st['npt'] / max(bn, 1),
                             st['nq'], st['nq'] / max(bn, 1), st['cidc'], st['myf'], st['gxy']))
                out.write('  格: 格数=%d (%.1f/核)  Σqn=%d  qn/格=%.1f  al64/格=%.1f  real/格=%.1f  real/al64=%.3f\n'                          % (st['cells'], st['cells'] / max(bn, 1), st['qnsum'],
                             st['qnsum'] / cells, st['al64sum'] / cells, st['realsum'] / cells,
                             st['realsum'] / max(st['al64sum'], 1)))
                out.write('  网格: G=%d  C=%d  span/轴=%.1f  gxy=%d\n'
                          % (st['G'], st['C'], st['span'] / max(bn, 1), st['gxy'] / max(bn, 1)))
                out.write('  路由: spOK=%d(%.1f%%)  postS=%d  halo=%d  soaBase0=%d  soaBase=%d  soaOK=%d\n'
                          % (st['spok'], 100.0 * st['spok'] / cells, st['posts'], st['halo'],
                             st['soa0'], st['soab'], st['soa']))
                out.write('  SoA: batch=%d  Σnb=%d  GatherMask=%d  Σnh=%d  nh/查询=%.2f\n'
                          % (st['batch'], st['nbs'], st['gm'], st['nhsum'],
                             st['nhsum'] / max(st['nbs'], 1)))
                out.write('  排序: poolg=%d  calib=%d  spcal=%d  sort32=%d (pair %d)  mrg=%d (pair %d)\n'
                          % (st['poolg'], st['calib'], st['spcal'], st['sort32'], st['spairs'],
                             st['mrg'], st['mpairs']))
                if st['nq'] and st['qnsum']:
                    out.write('  一致性: Σqn=%d vs Σnq=%d（应相等）\n' % (st['qnsum'], st['nq']))
                out.flush()
    finally:
        out.close()
    sys.stdout.write(io.open(path, encoding='utf-8').read())


if __name__ == '__main__':
    main()
