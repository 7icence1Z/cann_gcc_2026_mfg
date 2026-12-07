# -*- coding: utf-8 -*-
# =====================================================================
# [v2609-c3fast] 选路探针：**在判题拓扑 bn=40 上，c3 形状到底进哪条臂？**
#
# 为什么必须先做（AGENTS §9 ⑳ / v2597 的教训）：
#   `v2597-c3vec` 的机制装在 `RadiusGridScan` 里，而它的本地 c3-like 用例全是 `m=346`
#   （`m<512` ⇒ host 不开 USE_CSR ⇒ 必然 GridScan）⇒ 它**从没测过真 c3 的 m≈1500**。
#   `m>=512` 时 `Process` 的第一段就是 `RadiusGlobalCSR<2,true>`（`if constexpr (!SMALL_US && USE_CSR)`），
#   一旦它返回 true 就 `return`，GridScan 一行都不跑。
#
#   本脚本把 6 条臂的**入口命中次数**塞进 kernel，用 `build/v2202_suite/run_suite.py` 的
#   g++ + 40 线程真同步驱动跑 c3 形状（n=16384 / K=64 / f16 / D=2 / bn=40 / m 扫 346→1500），
#   直接数"谁被进过几次"，并与 golden 逐字节对拍（证明没跑歪）。
#
# 用法: python -X utf8 -B build/v2609_armprobe.py [包名，默认 v2597-c3vec]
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

OUTD = os.path.join(HERE, 'v2609_armprobe_out')
os.makedirs(OUTD, exist_ok=True)
rs.OUTD = OUTD
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

DECL = ('// [v2609 armprobe] 逐臂入口计数\n'
        'static long long g_arm_csr = 0;    // RadiusGlobalCSR 进入次数（bn==40 且 !seg）\n'
        'static long long g_arm_grid = 0;   // RadiusGridScan 进入次数\n'
        'static long long g_arm_t4 = 0;     // RadiusTile4Scan 进入次数\n'
        'static long long g_arm_cells = 0;  // RadiusQueryCells 进入次数\n'
        'static long long g_arm_ubd = 0;    // RadiusUbDirect 进入次数\n'
        'static long long g_arm_vgh = 0;    // RadiusVecGateScanHalf 进入次数\n'
        'static long long g_arm_vg = 0;     // RadiusVecGateScan 进入次数\n'
        'static void __attribute__((destructor)) g_arm_rep(void) {\n'
        '    fprintf(stderr, "ARM csr=%lld grid=%lld t4=%lld cells=%lld ubd=%lld vgh=%lld vg=%lld\\n",\n'
        '            g_arm_csr, g_arm_grid, g_arm_t4, g_arm_cells, g_arm_ubd, g_arm_vgh, g_arm_vg);\n'
        '}\n')

# (锚点, 计数器名) —— 锚点必须在包内**唯一**
INJ = [
    ('    if (a.seg || a.bn != 40) { return false; }\n'
     '    if (a.bid < 0 || a.bid >= 40) { return false; }',
     'csr'),
    ('    // ===== [v431 · 本包唯一变量] NB 按形状派发（cfg = c6 专用）', 'grid'),
    ('    if constexpr (DD != 2) {\n        return false;   // D=3 一格不碰', 't4'),
    ('    const int64_t slots=a.m*a.k;', 'cells'),
    ('    if constexpr (DD != 2 || FP16) { return false; } else {', 'ubd'),
]


def patch_core(core, pkg):
    for old, nm in INJ:
        cnt = core.count(old)
        assert cnt == 1, '%s: 锚点命中 %d 次（期望 1）: %s' % (pkg, cnt, old[:60])
        core = core.replace(old, '__atomic_fetch_add(&g_arm_%s, 1, __ATOMIC_RELAXED);\n%s' % (nm, old))
    return core


def main(argv):
    pkg = [a for a in argv[1:] if not a.startswith('-')]
    pkg = pkg[0] if pkg else 'v2597-c3vec'
    # build_exe 内部用 rs.INJ 打补丁：(old, new) 对
    _a0 = 'struct RadiusCoreArgs {'
    rs.INJ[0:0] = [(_a0, DECL + _a0)]
    rs.INJ.extend([(old, '__atomic_fetch_add(&g_arm_%s, 1, __ATOMIC_RELAXED);\n%s' % (nm, old))
                   for old, nm in INJ])
    exe, cdt = rs.build_exe(pkg, '_v2609arm')
    print('[v2609 armprobe] %s  编译 OK %.2f s' % (pkg, cdt))

    CASES = [
        # name, n, m, d, k, r, dtype
        ('c3-m346-sparse',  16384,  346, 2, 64, 0.126, 'f16'),
        ('c3-m512-sparse',  16384,  512, 2, 64, 0.126, 'f16'),
        ('c3-m1500-sparse', 16384, 1500, 2, 64, 0.126, 'f16'),
        ('c3-m1500-med',    16384, 1500, 2, 64, 2.0,   'f16'),
        ('c3-m1500-dense',  16384, 1500, 2, 64, 6.0,   'f16'),
        ('c3-m2048-sparse', 16384, 2048, 2, 64, 0.126, 'f16'),
        # [v2609] 安全闸的回退证据：坐标域 [0,400) / G=16 ⇒ cs≈25 ⇒ 闸 r<=18.75
        #   r=20 ⇒ 刚好越闸 ⇒ 期望 csr=40（进过）但 grid=40（回退）且仍 PASS
        #   r=100 ⇒ r≈4h，纯 3×3 池物理装不下 ⇒ 必须回退，否则就是 WA
        ('c3-m346-med2',    16384,  346, 2, 64, 20.0,  'f16'),
        ('c3-m346-huger',   16384,  346, 2, 64, 100.0, 'f16'),
        # [v2609] 判题「稠密假设」那一档：坐标域 half=4（span≈8）⇒ 格边长 0.5 < r=2.0
        #   ⇒ 臂内 L4656 把格边长夹到 2.0，闸 r <= 0.75h 必熔断 ⇒ 期望 csr=40 / csrok=0 / grid=40 且 PASS
        ('c3-m346-r2half4', 16384,  346, 2, 64, 2.0,   'f16', 4),
        ('c3-m346-r126h4',  16384,  346, 2, 64, 0.126, 'f16', 4),
    ]
    print('%-18s b%-2s %-5s %-22s %s' % ('case', '', '', 'arms', 'csrok/40'))
    bad = 0
    for it in CASES:
        name, n, m, d, k, r, dt = it[:7]
        half = (it[7] if len(it) > 7 else 400)      # [v2609] 第 8 位 = 坐标半域（默认 400）
        case = ab.case_of(name, n, m, d, k, r, ign=False, dtype=dt,
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                          nohit=False, same=False, bx=1, by=1, half=half)
        c = case[1]
        for bn in (40,):
            out = os.path.join(OUTD, '%s_%s_b%d.txt' % (pkg, name, bn))
            raw, err = ab.run(exe, c, out, bn)
            if raw is None:
                print('%-18s b%-2d CRASH %s' % (name, bn, (err or '')[-200:]))
                bad += 1
                continue
            ok, msg, det = rs.cmp_gold(raw, c)
            st = rs.parse_all(err)
            arm = {}
            for ln in (err or '').split('\n'):
                if ln.startswith('ARM '):
                    for it in ln[4:].split():
                        kv = it.split('=', 1)
                        if len(kv) == 2:
                            arm[kv[0]] = int(kv[1])
            desc = ' '.join('%s=%d' % (kk, arm.get(kk, 0))
                            for kk in ('csr', 'grid', 't4', 'cells', 'ubd', 'vgh', 'vg'))
            print('%-18s b%-2d %-5s %-22s csrok=%d %s' % (
                name, bn, 'PASS' if ok else 'FAIL', desc, st.get('csrok', -1),
                ('' if ok else det)))
            if not ok:
                bad += 1
    print('-' * 100)
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL'))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
