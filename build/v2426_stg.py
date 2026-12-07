# -*- coding: utf-8 -*-
"""v2426_stg · 插桩读数：`RadiusSmallDirect` 的点 DMA **分块轮转**到底按什么参数在跑。

为什么必须补这一道（AGENTS §9 ⑳ / §0.6「插桩执行计数」）：
  本包的唯一变量是「点 DMA 由 1 条整段 → `kb` 块按核号 modulo 轮转」，但
  ① `run_suite.py` / `v2325_us_tu.py` 的驱动在 `bn=1` 下只有一个核 ⇒ 起始块恒 0；
  ② 这条路径只活在 `SMALL_US=1` 的 µs key 里，`run_suite.py`（ms key）**一行都不执行**它。
  ⇒ 必须用 kernel 自带的 `V2426_STG` 计数器（`#ifdef` 包住，提交构建里 0 字节）把
  「逐核起始块号 / 块数 / 实际 DMA 条数 / 32 B 粒度总数」实测出来，并另挂 `ok` / `nq`。

做法（只在内存里改 TU 文本，不碰任何冻结文件）：
  ① `#define V2426_STG 1` 让 kernel 的计数器编进来；
  ② 在薄路径两个 `return true` 出口记 `ok / nq`（按 `a.bid` 索引，不靠进入顺序）；
  ③ 用 `build/v2202_suite` 同一套 shim + `tools/radius_ref.py` 朴素 golden，`SMALL_US=1`；
  ④ 从 stderr 的析构 dump 里读回逐核读数。

跑法：python -X utf8 -B build/v2426_stg.py v2426-contendstagger
"""
import io
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build'))
import run_suite as rs          # noqa: E402
import ab2dt as ab              # noqa: E402   (run_suite 已 import，这里取同一对象)

SUBS = [
    ('RadiusRunRange<DD, FP16>(av[(size_t)bid]);',
     'RadiusRunRange<DD, FP16, true, false>(av[(size_t)bid]);'),
    ('const bool r = RadiusGlobalCSR<DD, FP16>(av[(size_t)bid], V2202Sync{&bar});',
     'const bool r = false; (void)bar; (void)av[(size_t)bid];'),
]

# 逐核 ok / nq：薄路径的**两个** `return true` 出口都要记（`fastW` 批写支先返回）
INJ = [
    ('static int       g_v2426_gran[256] = {0};  // 逐核：32 B 粒度总数',
     'static int       g_v2426_gran[256] = {0};  // 逐核：32 B 粒度总数\n'
     'static int       g_v2426_nq[256]   = {0};  // [v2426_stg] 逐核查询数\n'
     'static int       g_v2426_ok[256]   = {0};  // [v2426_stg] 逐核是否走完薄路径'),
    ('        DataCopyPad(g1, o1l, {1, nbytes, 0, 0, 0});\n    }\n'
     '    SetFlag<HardEvent::MTE3_V>(0);\n    WaitFlag<HardEvent::MTE3_V>(0);\n    return true;',
     '        DataCopyPad(g1, o1l, {1, nbytes, 0, 0, 0});\n    }\n'
     '    SetFlag<HardEvent::MTE3_V>(0);\n    WaitFlag<HardEvent::MTE3_V>(0);\n'
     '    { const int ci = (int)(((uint32_t)a.bid) & 255u);\n'
     '      g_v2426_ok[ci] = 1; g_v2426_nq[ci] = (int)nq; }\n'
     '    return true;'),
    ('        }\n    }\n    PipeBarrier<PIPE_ALL>();\n    return true;\n}\n#endif  // RADIUS_HAVE_VEC',
     '        }\n    }\n'
     '    { const int ci = (int)(((uint32_t)a.bid) & 255u);\n'
     '      g_v2426_ok[ci] = 1; g_v2426_nq[ci] = (int)nq; }\n'
     '    PipeBarrier<PIPE_ALL>();\n    return true;\n}\n#endif  // RADIUS_HAVE_VEC'),
]

DUMP = (
    '\nstatic void v2426_dump() {\n'
    '    long long s = 0; int okc = 0, nz = 0, stg = 0; int seen = 0;\n'
    '    for (int i = 0; i < 256; ++i) {\n'
    '        if (!g_v2426_kb[i]) { continue; }\n'
    '        ++nz; s += g_v2426_nq[i];\n'
    '        if (g_v2426_ok[i]) { ++okc; }\n'
    '        if (g_v2426_cst[i] != 0) { ++seen; }\n'
    '        fprintf(stderr, "V2426 bid=%d kb=%d cst=%d dma=%d gran=%d nq=%d ok=%d\\n",\n'
    '                i, g_v2426_kb[i], g_v2426_cst[i], g_v2426_dma[i],\n'
    '                g_v2426_gran[i], g_v2426_nq[i], g_v2426_ok[i]);\n'
    '    }\n'
    '    fprintf(stderr, "V2426SUM calls=%lld cores=%d okcores=%d sumnq=%lld nzstart=%d\\n",\n'
    '            g_v2426_calls, nz, okc, s, seen);\n'
    '}\n'
    'namespace { struct V2426Dump { ~V2426Dump() { v2426_dump(); } } g_v2426_dump; }\n'
)

# 形状：n, m, D, k, r, dtype, by   （c1/c7/c8 的判题形状近似；bn=40 是 ms 拓扑、bn=20 是 µs 拓扑）
CASES = [
    ('c1-real n2048 d3k32 f32', 2048, 75, 3, 32, 2.08, 'f32', 1),
    ('c1      n2048 d3k32 f16', 2048, 75, 3, 32, 2.08, 'f16', 1),
    ('c7like  n1024 d3k8  f16', 1024, 77, 3, 8, 2.08, 'f16', 1),
    ('c8like  n1024 d2k8  f16', 1024, 28, 2, 8, 2.08, 'f16', 2),
    ('min     n64   d3k8  f32', 64, 40, 3, 8, 2.08, 'f32', 1),
]
BNS = [40, 20]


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
    assert '#ifdef V2426_STG' in core, 'kernel 里没有 V2426_STG 插桩块'
    for old, new in INJ:
        assert core.count(old) == 1, '插桩锚点命中 %d 次: %s' % (core.count(old), old[:70])
        core = core.replace(old, new)
    parts = [
        '// 自动生成（build/v2426_stg.py, SMALL_US 1 + V2426_STG）  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        '#define V2426_STG 1',
        rs.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1',
        rs.SHIMBASE + rs.SHIMTXT if isinstance(rs.SHIMBASE, str) else rs.SHIMBASE,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core,
        rs.RUNTIME,
        drv + rs.DUMP + DUMP,
    ]
    tu = os.path.join(rs.OUTD, '_tu_%s_v2426stg.cpp' % pkg)
    exe = os.path.join(rs.OUTD, '_%s_v2426stg.exe' % pkg)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败（v2426_stg）: %s' % pkg)
    return exe


def main(argv):
    pkgs = [a for a in argv[1:] if not a.startswith('-')] or ['v2426-contendstagger']
    for pkg in pkgs:
        exe = build_exe(pkg)
        print('=' * 118)
        print('[v2426_stg] pkg=%s   点 DMA 分块轮转实测（kernel 自带 V2426_STG 计数器）' % pkg)
        print('=' * 118)
        bad = 0
        for (name, n, m, d, k, r, dt, by) in CASES:
            for bn in BNS:
                if m < bn:
                    continue
                c = ab.case_of(name, n, m, d, k, r, ign=False, dtype=dt,
                               seed=(abs(hash(name)) & 0xFFFF) + 7, nohit=False,
                               same=False, bx=1, by=by, half=0)[1]
                out = os.path.join(rs.OUTD, 'v2426stg_%s_b%d.txt' % (pkg, bn))
                raw, err = ab.run(exe, c, out, bn)
                if raw is None:
                    print('  %-26s bn=%-3d CRASH %s' % (name, bn, (err or '')[-140:]))
                    bad += 1
                    continue
                ok, msg, _ = rs.cmp_gold(raw, c)
                rows = [tuple(int(x) for x in g) for g in
                        re.findall(r'V2426 bid=(\d+) kb=(\d+) cst=(-?\d+) dma=(\d+) '
                                   r'gran=(\d+) nq=(-?\d+) ok=(\d+)', err or '')]
                mm = re.search(r'V2426SUM calls=(-?\d+) cores=(-?\d+) okcores=(-?\d+) '
                               r'sumnq=(-?\d+) nzstart=(-?\d+)', err or '')
                if not mm:
                    print('  %-26s bn=%-3d 无 V2426SUM（薄路径一次没进）' % (name, bn))
                    bad += 1
                    continue
                calls, cores, okc, sumnq, nzst = (int(x) for x in mm.groups())
                starts = sorted(set(x[2] for x in rows))
                kbs = sorted(set(x[1] for x in rows))
                dmas = sorted(set(x[3] for x in rows))
                flag = ''
                if cores != bn:
                    flag += ' <== 有核没进薄路径(%d/%d)' % (cores, bn)
                if okc != bn:
                    flag += ' <== 有核 ok=0(%d)' % okc
                if sumnq != m:
                    flag += ' <== Σnq != m(%d)' % sumnq
                if bn >= 2 and len(starts) < 2:
                    flag += ' <== 起始块不足 2 种'
                if not ok:
                    flag += ' <== 对拍 FAIL ' + msg[:30]
                if flag:
                    bad += 1
                print('  %-26s bn=%-3d ok=%-5s calls=%-3d cores=%-3d okc=%-3d Σnq=%-4d'
                      ' kb=%s dma=%s 起始块=%s%s'
                      % (name, bn, 'PASS' if ok else 'FAIL', calls, cores, okc, sumnq,
                         kbs, dmas, starts, flag))
                if bn == 40 and name.startswith('c1-real'):
                    print('        逐核（bid: cst/nq）: ' +
                          ' '.join('%d:%d/%d' % (x[0], x[2], x[5]) for x in rows))
        print()
        print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL（%d 处）' % bad))
        return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
