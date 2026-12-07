# -*- coding: utf-8 -*-
"""v2275-c4c5-harvest 的**只读**触发计数探针（AGENTS.md 红线 20：bn=40 必须报"机制真跑了几次"）。

只插桩、不改任何 `ops/radius/` 文件。回答四个问题：
  1. `c4 P1`（批级 `Gather` 压实）在判题拓扑 `bn=40` 上**到底跑了几批**？覆盖多少 lane？
     坡道重建几次（`as` 变了几档）？
  2. `nhx > kk8 = 64` 的**越界压力**在稠密 fixture 上真的出现了吗？出现多少次？最大 `nhx`？
     （这是 P1 设计里唯一的结构性风险：`GatherMask` 写 `nhx` 个 lane ⇒ 若拿它直写行槽就会踩下一槽，
      本包改成"槽内压实 + 常量长度 `Gather`"就是为了消掉它，必须证明压力面真的被走到。）
  3. `c4 P4`（`C = 1024 -> 576`）真的把 c4 的格数上界改到 24/576 了吗？
  4. `c5 P-A`（`cidCache` 对 `DD==3` 关掉）在 c5/D=3 上真的恒 false、而 c4/D=2 上保持原样吗？

用法：`python -B build/v2275_p1probe.py [用例名过滤]`
输出：`build/v2275_p1probe.txt`（同时打到 stdout）
"""
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as rs  # noqa: E402

PKG = 'v2275-c4c5-harvest'

# --------------------------------------------------------------------------
# ① 计数器声明
# --------------------------------------------------------------------------
rs.DECL += (
    'static long long g_v5_blocks = 0;   // 进 RadiusGlobalCSR 的核数\n'
    'static long long g_v5_npt = 0;      // Σ 本核点数\n'
    'static long long g_v5_nq = 0;       // Σ 本核查询数\n'
    'static long long g_v5_cidT = 0;     // cidCache == true 的核数\n'
    'static long long g_v5_cidF = 0;     // cidCache == false 的核数\n'
    'static long long g_v5_cells = 0;    // Σ 本核负责的格数\n'
    'static long long g_v5_qnsum = 0;    // Σ qn（校验 Σqn == Σnq）\n'
    'static long long g_v5_al64 = 0;     // Σ al64\n'
    'static long long g_v5_spok = 0;     // spOK == true 的格数\n'
    'static long long g_v5_posts = 0;    // postS == true 的格数\n'
    'static long long g_v5_halo = 0;     // useHalo == true 的格数\n'
    'static long long g_v5_G = 0;        // Σ 选中网格边 Gs\n'
    'static long long g_v5_C = 0;        // Σ 选中格数上界 Cp\n'
    'static long long g_v5_cellG = 0;    // 参与 G/C 统计的核数（= G 的除数）\n'
    'static long long g_v5_p1cell = 0;   // p1 == true 的格数\n'
    'static long long g_v5_p1rb = 0;     // p1 坡道重建次数（as 换档）\n'
    'static long long g_v5_p1bt = 0;     // p1 批数（一次 Gather + 一次 Cast 的批）\n'
    'static long long g_v5_p1lane = 0;   // Σ nb*kk8（p1 走 Gather 的总 lane 数）\n'
    'static long long g_v5_qtot = 0;     // spOK 批里统计到的查询数\n'
    'static long long g_v5_nhsum = 0;    // Σ nhv\n'
    'static long long g_v5_ovf = 0;      // nhv > kk 的查询数（越界压力面）\n'
    'static long long g_v5_nhmax = 0;    // max nhv\n'
    'static long long g_v5_pick = 0;     // 容量闸选中的次数（= 进 CSR 的核数）\n'
    'static long long g_v5_cpsum = 0;    // Σ 选中的 Cp（P4：应恒 576）\n'
    'static long long g_v5_cp576 = 0;    // Cp == 576 的次数\n'
    'static long long g_v5_cp1024 = 0;   // Cp == 1024 的次数（P4 后应为 0）\n'
    'static long long g_v5_ci0b = 0;     // 起始档 ci0 == 1 的核数（P4 直接命中数）\n'
)

rs.DUMP = rs.DUMP + (
    '\nnamespace { struct V5Dump { ~V5Dump() {\n'
    '    fprintf(stderr, "ST2 blocks=%lld npt=%lld nq=%lld cidT=%lld cidF=%lld "\n'
    '        "cells=%lld qnsum=%lld al64=%lld spok=%lld posts=%lld halo=%lld "\n'
    '        "G=%lld C=%lld cellG=%lld p1cell=%lld p1rb=%lld p1bt=%lld p1lane=%lld "\n'
    '        "qtot=%lld nhsum=%lld ovf=%lld nhmax=%lld "\n'
    '        "pick=%lld cpsum=%lld cp576=%lld cp1024=%lld ci0b=%lld\\n",\n'
    '        g_v5_blocks, g_v5_npt, g_v5_nq, g_v5_cidT, g_v5_cidF,\n'
    '        g_v5_cells, g_v5_qnsum, g_v5_al64, g_v5_spok, g_v5_posts, g_v5_halo,\n'
    '        g_v5_G, g_v5_C, g_v5_cellG, g_v5_p1cell, g_v5_p1rb, g_v5_p1bt, g_v5_p1lane,\n'
    '        g_v5_qtot, g_v5_nhsum, g_v5_ovf, g_v5_nhmax,\n'
    '        g_v5_pick, g_v5_cpsum, g_v5_cp576, g_v5_cp1024, g_v5_ci0b);\n'
    '} } g_v5_dump; }\n'
)

# --------------------------------------------------------------------------
# ② 插桩（同一条语句"前缀/后缀"注入，不新增行 ⇒ 不改变父包语义）
# --------------------------------------------------------------------------
rs.INJ = [
    # 核级：npt / nq / cidCache（P-A：D=3 应恒 false）
    ('const bool cidCache = (DD == 2) && (npt + nq <= (int64_t)((int32_t)RadiusCsrUB<DD>::pcap - cidBase));',
     'const bool cidCache = (DD == 2) && (npt + nq <= (int64_t)((int32_t)RadiusCsrUB<DD>::pcap - cidBase));\n'
     '    { __atomic_fetch_add(&g_v5_blocks, 1, __ATOMIC_RELAXED);\n'
     '      __atomic_fetch_add(&g_v5_npt, (long long)npt, __ATOMIC_RELAXED);\n'
     '      __atomic_fetch_add(&g_v5_nq, (long long)nq, __ATOMIC_RELAXED);\n'
     '      if (cidCache) { __atomic_fetch_add(&g_v5_cidT, 1, __ATOMIC_RELAXED); }\n'
     '      else { __atomic_fetch_add(&g_v5_cidF, 1, __ATOMIC_RELAXED); } }'),
    # P4：选中的 G / Cp
    ('RadiusProbeHook(15, C);',
     '{ __atomic_fetch_add(&g_v5_G, (long long)G, __ATOMIC_RELAXED);\n'
     '  __atomic_fetch_add(&g_v5_C, (long long)C, __ATOMIC_RELAXED);\n'
     '  __atomic_fetch_add(&g_v5_cellG, 1, __ATOMIC_RELAXED); }\n'
     '    RadiusProbeHook(15, C);'),
    # 每格：qn
    ('const int32_t qn  = qHi - qLo;',
     'const int32_t qn  = qHi - qLo;\n'
     '        { __atomic_fetch_add(&g_v5_cells, 1, __ATOMIC_RELAXED);\n'
     '          __atomic_fetch_add(&g_v5_qnsum, (long long)qn, __ATOMIC_RELAXED); }'),
    # 每格：al64
    ('const int32_t al64 = (used + 63) & ~63;',
     'const int32_t al64 = (used + 63) & ~63;\n'
     '        { __atomic_fetch_add(&g_v5_al64, (long long)al64, __ATOMIC_RELAXED); }'),
    # 每格：postS / spOK / halo
    ('const bool postS = spOK && (!useHalo) && (((DD) == 3) ? (qn <= 16) : (qn <= 8));',
     'const bool postS = spOK && (!useHalo) && (((DD) == 3) ? (qn <= 16) : (qn <= 8));\n'
     '        { if (spOK) { __atomic_fetch_add(&g_v5_spok, 1, __ATOMIC_RELAXED); }\n'
     '          if (postS) { __atomic_fetch_add(&g_v5_posts, 1, __ATOMIC_RELAXED); }\n'
     '          if (useHalo) { __atomic_fetch_add(&g_v5_halo, 1, __ATOMIC_RELAXED); } }'),
    # P4：起始档 ci0 == 1 的核数（P4 的直接命中）
    ('            if ((!f16s) && (!FP16) && (kk == 64) && (ci0 < 1)) { ci0 = 1; }',
     '            if ((!f16s) && (!FP16) && (kk == 64) && (ci0 < 1)) { ci0 = 1; }\n'
     '            if (ci0 == 1) { __atomic_fetch_add(&g_v5_ci0b, 1, __ATOMIC_RELAXED); }'),
    # P4：容量闸真正选中的 Cp（不依赖 `#ifdef RADIUS_PROBE` 的 hook）
    ('                                G = gsC[ci]; C = cp; hInO1 = hO1c; qInO0 = qs;',
     '                                G = gsC[ci]; C = cp; hInO1 = hO1c; qInO0 = qs;\n'
     '                                { __atomic_fetch_add(&g_v5_pick, 1, __ATOMIC_RELAXED);\n'
     '                                  __atomic_fetch_add(&g_v5_cpsum, (long long)cp, __ATOMIC_RELAXED);\n'
     '                                  if (cp == 576) { __atomic_fetch_add(&g_v5_cp576, 1, __ATOMIC_RELAXED); }\n'
     '                                  if (cp == 1024) { __atomic_fetch_add(&g_v5_cp1024, 1, __ATOMIC_RELAXED); } }'),
    # P1：格数 + 坡道重建次数
    ('                if (p1 && (as != p1As)) {',
     '                if (p1) { __atomic_fetch_add(&g_v5_p1cell, 1, __ATOMIC_RELAXED); }\n'
     '                if (p1 && (as != p1As)) {\n'
     '                    __atomic_fetch_add(&g_v5_p1rb, 1, __ATOMIC_RELAXED);'),
    # P1：批数 + lane 数（挂在 Gather 调用后面，等价于每批一次）
    ('                            Gather(u.tmp, u.dd, rp.template ReinterpretCast<uint32_t>(), 0u,\n'
     '                                   (uint32_t)(nb * kk8));',
     '                            Gather(u.tmp, u.dd, rp.template ReinterpretCast<uint32_t>(), 0u,\n'
     '                                   (uint32_t)(nb * kk8));\n'
     '                            { __atomic_fetch_add(&g_v5_p1bt, 1, __ATOMIC_RELAXED);\n'
     '                              __atomic_fetch_add(&g_v5_p1lane, (long long)(nb * kk8), __ATOMIC_RELAXED); }'),
    # 整个批一次 V->S 之后：Σnh / nhx>kk / max nhx
    ('PipeBarrier<PIPE_ALL>();          // 整个批 **一次** V→S：`nhv[]` 全部可见',
     'PipeBarrier<PIPE_ALL>();          // 整个批 **一次** V→S：`nhv[]` 全部可见\n'
     '                        { for (int32_t tq2 = 0; tq2 < nb; ++tq2) {\n'
     '                            const long long hn2 = (long long)nhv[tq2];\n'
     '                            __atomic_fetch_add(&g_v5_nhsum, hn2, __ATOMIC_RELAXED);\n'
     '                            __atomic_fetch_add(&g_v5_qtot, 1, __ATOMIC_RELAXED);\n'
     '                            if (hn2 > (long long)(int32_t)kk) {\n'
     '                                __atomic_fetch_add(&g_v5_ovf, 1, __ATOMIC_RELAXED); }\n'
     '                            if (hn2 > __atomic_load_n(&g_v5_nhmax, __ATOMIC_RELAXED)) {\n'
     '                                __atomic_store_n(&g_v5_nhmax, hn2, __ATOMIC_RELAXED); } } }'),
] + rs.INJ


CASES = [
    # 判题近似（c4 真密度）：P1 应大量触发；P4 应把 G/C 从 32/1024 挪到 24/576
    ('c4-judgehz', dict(n=20480, m=24576, d=2, k=64, r=6.0, half=250)),
    # 小形状自检：P1 **不应**触发（qn 太小）
    ('c4-small-m512', dict(n=16385, m=512, d=2, k=64, r=6.0, half=400)),
    # 越界压力面 ①：half=125 ⇒ span ~124、h ≈ 4x 判题密度（本仓台账记 nhx ≈ 150 > kk=64）
    ('c4-judgeish', dict(n=20480, m=24576, d=2, k=64, r=6.0, half=125)),
    # 越界压力面 ②：half=60 ⇒ 更稠（nhx 更可能远超 kk，压 GatherMask/al 的饱和边）
    ('c4-dense60', dict(n=20480, m=24576, d=2, k=64, r=6.0, half=60)),
    # c5（D=3）：P-A 应使 cidCache 恒 false；P1 闸门应恒 false
    ('c5-judgeish', dict(n=61440, m=5120, d=3, k=64, r=3.0, half=200)),
]


def main():
    path = os.path.join(ROOT, 'build', 'v2275_p1probe.txt')
    out = io.open(path, 'w', encoding='utf-8', newline='\n')
    exe, cdt = rs.build_exe(PKG, '_v5p')
    out.write('包 %s 编译 OK %.2f s -> %s\n' % (PKG, cdt, os.path.basename(exe)))
    out.write('=' * 108 + '\n')
    try:
        pick = sys.argv[1] if len(sys.argv) > 1 else ''
        for name, kw in CASES:
            if pick and pick not in name:
                continue
            _, case = rs.ab.case_of(name, kw['n'], kw['m'], kw['d'], kw['k'], kw['r'],
                                    ign=False, dtype='f32', seed=7, nohit=False,
                                    same=False, bx=1, by=1, half=kw['half'])
            bn = 40
            op = os.path.join(rs.OUTD, 'v5p_%s_b%d.txt' % (name, bn))
            raw, err = rs.ab.run(exe, case, op, bn)
            st = rs.parse_all(err or '')
            gok, gmsg, _ = rs.cmp_gold(raw, case) if raw is not None else (False, 'CRASH', '')
            out.write('---- %-14s n=%-6d m=%-6d d=%d half=%-4d bn=%d  golden=%s\n'
                      % (name, kw['n'], kw['m'], kw['d'], kw['half'], bn,
                         'OK' if gok else gmsg))
            for k in ('blocks', 'npt', 'nq', 'cidT', 'cidF', 'cells', 'qnsum', 'al64', 'spok',
                      'posts', 'halo', 'G', 'C', 'cellG', 'p1cell', 'p1rb', 'p1bt', 'p1lane',
                      'qtot', 'nhsum', 'ovf', 'nhmax', 'pick', 'cpsum', 'cp576', 'cp1024', 'ci0b'):
                st.setdefault(k, 0)
            cells = st['cells'] or 1
            gdiv = st['cellG'] or 1
            out.write('  核: blocks=%d/%d  npt=%d (%.1f/核)  nq=%d (%.1f/核)  cidCache 真/假=%d/%d\n'
                      % (st['blocks'], bn, st['npt'], st['npt'] / max(bn, 1),
                         st['nq'], st['nq'] / max(bn, 1), st['cidT'], st['cidF']))
            out.write('  格: 格数=%d (%.1f/核)  Σqn=%d  qn/格=%.2f  al64/格=%.1f  spOK=%d(%.1f%%)  postS=%d  halo=%d\n'
                      % (st['cells'], st['cells'] / max(bn, 1), st['qnsum'],
                         st['qnsum'] / cells, st['al64'] / cells, st['spok'],
                         100.0 * st['spok'] / cells, st['posts'], st['halo']))
            out.write('  网格(P4): G/核=%.2f  Cp/核=%.2f  (Σ G=%d Σ Cp=%d over %d 核)  '
                      'P4 直接命中 ci0==1 = %d 核;  容量闸选中 %d 次, Cp=576 %d 次 / Cp=1024 %d 次\n'
                      % (st['G'] / gdiv, st['C'] / gdiv, st['G'], st['C'], st['cellG'],
                         st['ci0b'], st['pick'], st['cp576'], st['cp1024']))
            out.write('  P1: 格数=%d (%.1f%% of spOK)  坡道重建=%d  批数=%d  Σlane=%d  lanes/批=%.0f\n'
                      % (st['p1cell'], 100.0 * st['p1cell'] / max(st['spok'], 1), st['p1rb'],
                         st['p1bt'], st['p1lane'], st['p1lane'] / max(st['p1bt'], 1)))
            out.write('  命中: 查询=%d  Σnh=%d  nh/查询=%.2f  max_nh=%d  nh>kk 的查询=%d (%.2f%%)\n'
                      % (st['qtot'], st['nhsum'], st['nhsum'] / max(st['qtot'], 1),
                         st['nhmax'], st['ovf'], 100.0 * st['ovf'] / max(st['qtot'], 1)))
            out.write('  一致性: Σqn=%d vs Σnq=%d（应相等）\n' % (st['qnsum'], st['nq']))
            out.flush()
    finally:
        out.close()
    sys.stdout.write(io.open(path, encoding='utf-8').read())


if __name__ == '__main__':
    main()
