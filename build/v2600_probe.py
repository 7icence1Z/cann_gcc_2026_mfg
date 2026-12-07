# -*- coding: utf-8 -*-
# =====================================================================
# [v2600-c6cells] 一次性 bn=40 插桩探针
#
# 为什么必须单独做（AGENTS §9 ⑳）：
#   本地常设门禁 `v2202_suite` 的 c6 用例只有 `bn=1`（`c6-d2k8-f32`），而本包改的是
#   **按核分派的臂选择**。bn=1 下 `q0=0,q1=m` 只有一条"核"，哪怕新臂写错、或某核回退，
#   逐字节对拍也可能全绿。本脚本强制 `bn=40`（判题拓扑）+ 40 线程伪并发，数出：
#     gate = c6cells 门为真的核数        （期望 40）
#     enter/ok = 真正进入 `RadiusQueryCells` / 返回 true 的核数（期望 40 / 40）
#     fall = 门为真但 cells 没接的核数    （期望 0）
#     t4  = 落到 `RadiusTile4Scan<DD,false>` 的核数（父包期望 40，本包期望 0）
#     cells/rows = 被本核认领的格数 / 这些格里装下的查询数（Σrows 必须 == m）
#   同时每个用例仍与 golden 逐字节对拍。
#
# 用法: python -X utf8 -B build/v2600_probe.py [包名] [--base]
#   `--base`  : 只插 t4 计数（父包 v2571-yub 没有 c6cells 门，锚点不同）
# 判据: 候选包 gate=enter=ok=40、fall=0、t4=0、Σrows==m；父包 t4=40、cells 从不进入。
# =====================================================================
import importlib.util
import os
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

_spec = importlib.util.spec_from_file_location(
    'rs2202', os.path.join(HERE, 'v2202_suite', 'run_suite.py'))
rs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rs)
ab = rs.ab

OUTD = os.path.join(HERE, 'v2600_probe_out')
os.makedirs(OUTD, exist_ok=True)
rs.OUTD = OUTD
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

DECL = ('#include <cstdio>\n'
        '// [v2600 probe] 计数器（40 线程伪并发 ⇒ 一律 __atomic_fetch_add）\n'
        'static long long g_v2600_gate = 0;   // c6cells 门为真的核数\n'
        'static long long g_v2600_enter = 0;  // 过 cells 自身 gate 的核数\n'
        'static long long g_v2600_ok = 0;     // RadiusQueryCells 返回 true 的核数\n'
        'static long long g_v2600_fall = 0;   // 门为真但 cells 没接的核数\n'
        'static long long g_v2600_t4 = 0;     // 进 RadiusTile4Scan<,false> 的核数\n'
        'static long long g_v2600_cells = 0;  // 被认领的 cells 格数\n'
        'static long long g_v2600_rows = 0;   // 这些格里装下的查询数（Σ == m）\n'
        'static void __attribute__((destructor)) g_v2600_rep(void) {\n'
        '    fprintf(stderr, "V2600 gate=%lld enter=%lld ok=%lld fall=%lld t4=%lld cells=%lld rows=%lld\\n",\n'
        '            g_v2600_gate, g_v2600_enter, g_v2600_ok, g_v2600_fall,\n'
        '            g_v2600_t4, g_v2600_cells, g_v2600_rows);\n'
        '}\n')

# 两个包都有的锚点：`RadiusTile4Scan<,false>` 调用点 + `RadiusQueryCells` 自身 gate 前
INJ_COMMON = [
    ('                if (RadiusTile4Scan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }',
     '                __atomic_fetch_add(&g_v2600_t4, 1, __ATOMIC_RELAXED);\n'
     '                if (RadiusTile4Scan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'),
]

INJ_CAND = [
    # 1) c6cells 门为真（紧跟 c6cells 声明之后的 armWorth 行前）
    ('        bool armWorth = ((float)a.n * (0.156f - 6.0f / 128.0f) - 1400.0f',
     '        if (c6cells) { __atomic_fetch_add(&g_v2600_gate, 1, __ATOMIC_RELAXED); }\n'
     '        bool armWorth = ((float)a.n * (0.156f - 6.0f / 128.0f) - 1400.0f'),
    # 2) cells 自身 gate 通过（插在 `const int nc` 之前）
    ('    const int nc = (a.n > 32768) ? 40 : 80;',
     '    __atomic_fetch_add(&g_v2600_enter, 1, __ATOMIC_RELAXED);\n'
     '    const int nc = (a.n > 32768) ? 40 : 80;'),
    # 3) cells 成功返回
    ('    PipeBarrier<PIPE_ALL>();\n    return true;\n}\n\n#endif  // RADIUS_HAVE_VEC（v722 新臂）',
     '    __atomic_fetch_add(&g_v2600_ok, 1, __ATOMIC_RELAXED);\n'
     '    PipeBarrier<PIPE_ALL>();\n    return true;\n}\n\n#endif  // RADIUS_HAVE_VEC（v722 新臂）'),
    # 4) 认领格 + 格里查询数
    ('        if (ticket<qs0 || ticket>=qs1) { continue; }',
     '        if (ticket<qs0 || ticket>=qs1) { continue; }\n'
     '        __atomic_fetch_add(&g_v2600_cells, 1, __ATOMIC_RELAXED);'),
    ('            int size=RadiusCellRows<DD,FP16>(a,u,epoch,length,bin,width,cuts);',
     '            int size=RadiusCellRows<DD,FP16>(a,u,epoch,length,bin,width,cuts);\n'
     '            __atomic_fetch_add(&g_v2600_rows, (long long)size, __ATOMIC_RELAXED);'),
    # 5) 门为真但没接 ⇒ fall
    ('        if (a.bx == 1 && a.by == 1 && (c6cells || armWorth) &&\n'
     '            RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }',
     '        bool c6ret = false;\n'
     '        if (a.bx == 1 && a.by == 1 && (c6cells || armWorth)) {\n'
     '            c6ret = RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);\n'
     '            if (c6ret) { return; }\n'
     '        }\n'
     '        if (c6cells && !c6ret) { __atomic_fetch_add(&g_v2600_fall, 1, __ATOMIC_RELAXED); }'),
]

CASES = [
    # (name, n, m, D, K, r, half)
    ('c6-n512-m2048-k32',   512, 2048, 2, 32,  4.0, 400),
    ('c6-n512-m2048-k32-s', 512, 2048, 2, 32,  6.0, 400),
    ('c6-n512-m512-k32',    512,  512, 2, 32,  6.0, 400),
    ('c6-n1024-m2048-k32', 1024, 2048, 2, 32,  4.0, 400),
    ('c6-n1024-m2048-k32-s', 1024, 2048, 2, 32, 6.0, 400),
    ('c6-n1536-m2048-k16', 1536, 2048, 2, 16,  6.0, 400),
    ('c6-n2048-m2048-k32', 2048, 2048, 2, 32,  4.0, 400),
    ('c6-n2048-m2048-k32-s', 2048, 2048, 2, 32, 6.0, 400),
    ('c6-n2048-m4096-k32', 2048, 4096, 2, 32,  6.0, 400),
    ('c6-n4096-m2048-k32', 4096, 2048, 2, 32,  6.0, 400),
    ('c6-n4096-m4096-k16', 4096, 4096, 2, 16,  6.0, 400),
    ('c6-n1024-m2048-k32-d', 1024, 2048, 2, 32, 2.0, 4),
    ('c6-n2048-m2048-k32-d', 2048, 2048, 2, 32, 2.0, 4),
]


def parse_v2600(err):
    d = {}
    for ln in (err or '').split('\n'):
        if not ln.startswith('V2600 '):
            continue
        for it in ln[len('V2600 '):].split():
            kv = it.split('=', 1)
            if len(kv) == 2:
                try:
                    d[kv[0]] = int(kv[1])
                except ValueError:
                    pass
    return d


def main(argv):
    args = [a for a in argv[1:] if not a.startswith('-')]
    base = '--base' in argv
    pkg = args[0] if args else ('v2571-yub' if base else 'v2600-c6cells')
    if base:
        rs.INJ[0:0] = INJ_COMMON
    else:
        rs.INJ[0:0] = INJ_CAND + INJ_COMMON
    rs.DECL = DECL + rs.DECL
    # 探针里跳过 `RadiusGlobalCSR`（它在 bn==40 时会抢走 c6 形态；本探针只看 RunRange 的臂选择）
    hit = 0
    for i, (old, new) in enumerate(rs.DRVFIX):
        if 'if (bn == 40 && !av[0].seg) {' in new:
            rs.DRVFIX[i] = (old, new.replace('if (bn == 40 && !av[0].seg) {',
                                             'if (false && bn == 40 && !av[0].seg) {'))
            hit += 1
    assert hit == 1, hit
    tag = '_v2600probe' + ('base' if base else '')
    exe, cdt = rs.build_exe(pkg, tag)
    print('[v2600 probe] %s  编译 OK %.2f s  bn=40' % (pkg, cdt))
    hdr = ('gate', 'enter', 'ok', 'fall', 't4', 'cells', 'rows')
    print('%-24s %-5s %-6s ' % ('case', 'b', 'gold') +
          ' '.join('%s=%-6s' % (h, '') for h in hdr))
    bad = 0
    for (name, n, m, d, k, r, hf) in CASES:
        case = ab.case_of(name, n, m, d, k, r, ign=False, dtype='f32',
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 11,
                          nohit=False, same=False, bx=1, by=1, half=hf)
        c = case[1]
        bn = 40
        out = os.path.join(OUTD, '%s_%s_b40.txt' % (pkg, name))
        raw, err = ab.run(exe, c, out, bn)
        if raw is None:
            print('%-24s b%-4d CRASH %s' % (name, bn, (err or '')[-200:]))
            bad += 1
            continue
        ok, msg, det = rs.cmp_gold(raw, c)
        st = parse_v2600(err)
        print('%-24s b%-4d %-6s ' % (name, bn, 'PASS' if ok else 'FAIL') +
              ' '.join('%s=%-6d' % (h, st.get(h, 0)) for h in hdr))
        if not ok:
            print('        └ %s' % det)
            bad += 1
    print('-' * 108)
    print('差异用例 %d' % bad)
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL'))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
