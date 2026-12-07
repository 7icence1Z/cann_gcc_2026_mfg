# -*- coding: utf-8 -*-
"""s8_width · 插桩读数：`RadiusSmallDirect` 每批实际展开了几条查询（批宽 `rem`）。

为什么必须补这一道（AGENTS.md §9 ⑳ / §0.6「插桩执行计数」）：
  本包的唯一变量是「批宽 4 -> 8」，但**判题四格的 `nq` 只有 3~4** ⇒ 在判题形状上
  `Sb = min(8, nq, …) = nq`，批宽根本没变。若不插桩，门禁全绿也只能证明"没回归"，
  证不出 `Sb > 4` 的那条路径**跑过**。本脚本用 kernel 自带的 `V2093_QVPROBE` 计数器
  （`#ifdef` 包住，提交构建里 0 字节）把 `rem` 实测出来。

做法（全程只在内存里改 TU 文本，不碰任何冻结文件）：
  ① `#define V2093_QVPROBE 1` 让 kernel L2293-2298/L2858-2862 的计数器编进来；
  ② 在 `g_v2093_qv_query += rem` 后面挂一行记账，记 `max(rem)`；
  ③ 用 `build/v2202_suite` 同一套 shim + `tools/radius_ref.py` 朴素 golden，跑同一批形状；
  ④ 从 stderr 的析构 dump 里读回 `batch / multi / query / maxrem`。

跑法：python -X utf8 -B build/s8_width.py [包名 …]      # 默认 s8 + 血统包对照
"""
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build'))
import run_suite as rs          # noqa: E402
import s8_ub                    # noqa: E402
ab = rs.ab

SUBS = [
    ('RadiusRunRange<DD, FP16>(av[(size_t)bid]);',
     'RadiusRunRange<DD, FP16, true, false>(av[(size_t)bid]);'),
    ('const bool r = RadiusGlobalCSR<DD, FP16>(av[(size_t)bid], V2202Sync{&bar});',
     'const bool r = false; (void)bar; (void)av[(size_t)bid];'),
]

INJ = [
    # 计数器声明旁加"观测到的最大批宽"与"每核 ok / nq"（判题拓扑核查用）
    ('static long long g_v2093_qv_save  = 0;   // 相对父包省下的 `PIPE_V` 道数 = 3*(rem-1)',
     'static long long g_v2093_qv_save  = 0;   // 相对父包省下的 `PIPE_V` 道数 = 3*(rem-1)\n'
     'static long long g_s8_maxrem      = 0;   // [s8_width] 观测到的最大批宽 rem\n'
     'static long long g_s8_okc         = 0;   // [s8_width] 走完薄路径并 return true 的核数\n'
     'static int       g_s8_nq[128]     = {0}; // [s8_width] 逐核 nq（按进入顺序）'),
    # 记账点：紧跟 query 计数（同一个 #ifdef 块内）
    ('        g_v2093_qv_query += (long long)rem;',
     '        g_v2093_qv_query += (long long)rem;\n'
     '        if ((long long)rem > g_s8_maxrem) { g_s8_maxrem = (long long)rem; }'),
    # 每核 ok / nq：只在"走完薄路径"的那个 return true 之前记（用足够长的上下文保证唯一）
    # 每核 ok / nq：走完薄路径 `return true` 的**两个**出口都要记（`fastW` 批写支先返回）
    ('        DataCopyPad(g1, o1l, {1, nbytes, 0, 0, 0});\n    }\n'
     '    SetFlag<HardEvent::MTE3_V>(0);\n    WaitFlag<HardEvent::MTE3_V>(0);\n    return true;',
     '        DataCopyPad(g1, o1l, {1, nbytes, 0, 0, 0});\n    }\n'
     '    SetFlag<HardEvent::MTE3_V>(0);\n    WaitFlag<HardEvent::MTE3_V>(0);\n'
     '    ++g_s8_okc;\n'
     '    if (g_s8_okc < 128) { g_s8_nq[g_s8_okc] = (int)nq; }\n'
     '    return true;'),
    ('        }\n    }\n    PipeBarrier<PIPE_ALL>();\n    return true;\n}\n#endif  // RADIUS_HAVE_VEC',
     '        }\n    }\n    ++g_s8_okc;\n'
     '    if (g_s8_okc < 128) { g_s8_nq[g_s8_okc] = (int)nq; }\n'
     '    PipeBarrier<PIPE_ALL>();\n    return true;\n}\n#endif  // RADIUS_HAVE_VEC'),
]

S8DUMP = (
    '\nnamespace { struct S8WideDump { ~S8WideDump() {\n'
    '    long long s = 0; for (int i = 1; i <= g_s8_okc && i < 128; ++i) { s += g_s8_nq[i]; }\n'
    '    fprintf(stderr, "S8WIDE batch=%lld multi=%lld query=%lld save=%lld maxrem=%lld okc=%lld sumnq=%lld nqs=",\n'
    '        g_v2093_qv_batch, g_v2093_qv_multi, g_v2093_qv_query,\n'
    '        g_v2093_qv_save, g_s8_maxrem, g_s8_okc, s);\n'
    '    for (int i = 1; i <= g_s8_okc && i < 128; ++i) { fprintf(stderr, "%d,", g_s8_nq[i]); }\n'
    '    fprintf(stderr, "\\n");\n'
    '} } g_s8_wide_dump; }\n'
)

# 形状：n, m, D, k, r, dtype, ign, same  （与 build/nqbug_probe.py 的 C1 同源）
# 判题拓扑核查：bn=40（ms 拓扑）、bn=20（µs 判题拓扑）、bn=11（host 压核后的真实核数）
CASES = [
    ('c1-real  n2048 d3k32 f16', 2048, 75, 3, 32, 2.08, 'f16', 0, False),
    ('c1       n2048 d3k32 f32', 2048, 75, 3, 32, 2.08, 'f32', 0, False),
    ('c1       n2048 d2k8  f16', 2048, 75, 2, 8, 2.08, 'f16', 0, False),
    ('c1       n1024 d3k32 f32', 1024, 75, 3, 32, 2.08, 'f32', 0, False),
    ('c7like   n1024 d3k8  f16', 1024, 77, 3, 8, 2.08, 'f16', 0, False),
]
BNS = [40, 20, 11, 10]


def build_exe(pkg):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX 锚点不唯一: %s' % old[:60]
        drv = drv.replace(old, new)
    for old, new in SUBS:
        assert drv.count(old) >= 1, 'µs TU 改写锚点不存在: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in INJ:
        assert core.count(old) == 1, '插桩锚点命中 %d 次: %s' % (core.count(old), old[:70])
        core = core.replace(old, new)
    parts = [
        '// 自动生成（build/s8_width.py, SMALL_US 1 + V2093_QVPROBE）  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        '#define V2093_QVPROBE 1',
        rs.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1',
        rs.SHIMBASE + rs.SHIMTXT if isinstance(rs.SHIMBASE, str) else rs.SHIMBASE,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core,
        rs.RUNTIME,
        drv + rs.DUMP + S8DUMP,
    ]
    tu = os.path.join(rs.OUTD, '_tu_%s_s8width.cpp' % pkg)
    exe = os.path.join(rs.OUTD, '_%s_s8width.exe' % pkg)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    import subprocess
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败（s8_width）: %s' % pkg)
    return exe


def expect(n, DD, fp16, k, nq):
    """模型侧的 Sb（与 kernel 同式，见 build/s8_ub.py）。"""
    _, sb, tl, _, _ = s8_ub.lay_new(n, DD, fp16, k, nq, 8)
    return sb


def main(argv):
    pkgs = [a for a in argv[1:] if not a.startswith('-')] or ['v2358-s8', 'v2354-ubal']
    for pkg in pkgs:
        exe = build_exe(pkg)
        print('=' * 118)
        print('[s8_width] pkg=%s   实测批宽（kernel 自带 V2093 计数器，`#ifdef` 打开后读回）' % pkg)
        print('=' * 118)
        print('  %-26s %-4s %-4s | %-9s %-9s %-7s %-6s | %-9s %-7s | %s'
              % ('形状', 'bn', 'nq', '期望Sb', '实测maxrem', '批轮数', '压查询',
                 '每核ok', 'Σnq', '对拍'))
        for (name, n, m, d, k, r, dt, ign, same) in CASES:
            for bn in BNS:
                nq = max((m * (b + 1)) // bn - (m * b) // bn for b in range(bn))
                c = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                               seed=(abs(hash(name)) & 0xFFFF) + 7,
                               nohit=False, same=same, bx=1, by=1, half=0)[1]
                out = os.path.join(rs.OUTD, 's8width_%s_b%d.txt' % (pkg, bn))
                raw, err = ab.run(exe, c, out, bn)
                if raw is None:
                    print('  %-26s %-4d %-4d | CRASH %s' % (name, bn, nq, (err or '')[-120:]))
                    continue
                mm = re.search(r'S8WIDE batch=(-?\d+) multi=(-?\d+) query=(-?\d+) '
                               r'save=(-?\d+) maxrem=(-?\d+) okc=(-?\d+) sumnq=(-?\d+)', err or '')
                w = tuple(int(x) for x in mm.groups()) if mm else (0, 0, 0, 0, -1, 0, -1)
                ok, msg, _ = rs.cmp_gold(raw, c)
                bad = ''
                if w[5] != bn:
                    bad += ' <== 有核没走薄路径'
                if w[6] != m:
                    bad += ' <== Σnq != m'
                print('  %-26s %-4d %-4d | %-9d %-9d %-7d %-6d | %-9d %-7d | %s%s'
                      % (name, bn, nq, expect(n, d, dt == 'f16', k, min(nq, 16)),
                         w[4], w[0], w[2], w[5], w[6],
                         'PASS' if ok else ('FAIL ' + msg[:28]), bad))
        print()


if __name__ == '__main__':
    main(sys.argv)
