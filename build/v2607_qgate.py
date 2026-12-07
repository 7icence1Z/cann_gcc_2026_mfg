# -*- coding: utf-8 -*-
"""v2607-c6qtile 本地门禁：34 例 suite 之外的 c6 形状矩阵（Tile4Scan 真臂）+ 插桩执行计数。

复用 build/v2202_suite/run_suite.py 的 TU 拼装 / golden 对拍（ab2dt + tools/radius_ref.py），
只做三件事：
  1. 换一组**用例**：D=2 / fp32 / !seg / !ignSame / k∈{8,16,24,32} / n≤7800 —— 即 c6 真臂
     （`RadiusTile4Scan`）的形状域，含 n=1960（判题 c6 实测值）与 n=512/780 退化档（n<1024
     被闸门挡下 ⇒ 必须走回落路，t4 期望 0）；
  2. 追加**插桩**（文本注入，不改包）：真臂入口核数、Σnq、na 分布、y 窗口命中/回退；
  3. bn=1 与 bn=40 都跑，逐例报 PASS/FAIL + ok 计数 + Σnq==m 校验（AGENTS §9⑳）。

用法：
  python -X utf8 -B build/v2607_qgate.py [包名] [-k 过滤子串]
默认包名 = v2607-c6qtile。
"""
import os
import sys
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import run_suite as rs          # noqa: E402
import ab2dt as ab              # noqa: E402

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

OUTD = os.path.join(HERE, 'v2607_qgate_out')
os.makedirs(OUTD, exist_ok=True)
rs.OUTD = OUTD                  # 与 v2202_suite/_out 隔离（并发跑 suite 时不串味）
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())
# 本地驱动：x/y 拷进 32 B 对齐缓冲（真机 ACL 保证对齐；std::vector 只有 16 B）
ab.DRV = os.path.join(OUTD, 'drv_al32.cpp')

# ---------------------------------------------------------------------------
# 插桩：DECL 全局量 + INJ 计数点 + DUMP 落 prints（全在 TU 文本里，不改包）
# ---------------------------------------------------------------------------
rs.DECL = rs.DECL + (
    'static long long g_v2607_t4 = 0;     // 穿透全部闸门、真跑 Tile4 臂的核数\n'
    'static long long g_v2607_nq = 0;     // Σ(qs1-qs0) 应与 m 相等\n'
    'static long long g_v2607_na1 = 0;    // 交错深度 1 的批数\n'
    'static long long g_v2607_na2 = 0;    // 交错深度 2 的批数\n'
    'static long long g_v2607_na4 = 0;    // 交错深度 4 的批数\n'
    'static long long g_v2607_ywin = 0;   // y 窗口 DataCopy 命中的段数\n'
    'static long long g_v2607_yfb = 0;    // y 窗口回退 GM 标量读的段数\n'
)

rs.INJ = rs.INJ + [
    # 真臂入口：放在 UB 布局首行 ⇒ 只有穿透全部闸门的核才计数
    ('        const uint32_t oMKP  = cur; cur = ((cur + 2u * nwtot * 4u + 63u) & ~63u);',
     '        __atomic_fetch_add(&g_v2607_t4, 1, __ATOMIC_RELAXED);\n'
     '        __atomic_fetch_add(&g_v2607_nq, (long long)(qs1 - qs0), __ATOMIC_RELAXED);\n'
     '        const uint32_t oMKP  = cur; cur = ((cur + 2u * nwtot * 4u + 63u) & ~63u);'),
    # 批交错深度分布
    ('                    const uint32_t mcntH = (uint32_t)((mcnt + 127u) & ~127u);',
     '                    if (na == 4u) { __atomic_fetch_add(&g_v2607_na4, 1, __ATOMIC_RELAXED); }\n'
     '                    else if (na == 2u) { __atomic_fetch_add(&g_v2607_na2, 1, __ATOMIC_RELAXED); }\n'
     '                    else { __atomic_fetch_add(&g_v2607_na1, 1, __ATOMIC_RELAXED); }\n'
     '                    const uint32_t mcntH = (uint32_t)((mcnt + 127u) & ~127u);'),
    # y 窗口命中 / 回退
    ('                    DataCopy(yiw, gy[(uint32_t)ybase], ylen);',
     '                    __atomic_fetch_add(&g_v2607_ywin, 1, __ATOMIC_RELAXED);\n'
     '                    DataCopy(yiw, gy[(uint32_t)ybase], ylen);'),
    ('                    for (int64_t q = 0; q < cnq; ++q) {\n'
     '                        __gm__ float *yf = gyf + (cqs0 + q) * DD;',
     '                    __atomic_fetch_add(&g_v2607_yfb, 1, __ATOMIC_RELAXED);\n'
     '                    for (int64_t q = 0; q < cnq; ++q) {\n'
     '                        __gm__ float *yf = gyf + (cqs0 + q) * DD;'),
]

rs.DUMP = rs.DUMP + (
    '\nnamespace { struct V2607Dump { ~V2607Dump() {\n'
    '    fprintf(stderr, "Q7 t4=%lld coreNq=%lld na1=%lld na2=%lld na4=%lld ywin=%lld yfb=%lld\\n",\n'
    '        g_v2607_t4, g_v2607_nq, g_v2607_na1, g_v2607_na2, g_v2607_na4,\n'
    '        g_v2607_ywin, g_v2607_yfb);\n'
    '} } g_v2607_dump; }\n'
)

# ---------------------------------------------------------------------------
# 用例：name, n, m, d, k, r, dtype, ign, same, half, bx, by, (bn...)
#   half=400 ⇒ 0.5 格点云（稀疏档，命中率≈10%）；half=4 ⇒ 极稠密（dense 档）
#   'q-' 前缀 = 期望真臂（t4 == bn）；'f-' = 期望被闸门挡下（t4 == 0）；'g-' = qt4=2 回归
# ---------------------------------------------------------------------------
CASES = [
    ('q-n1960-k32-m4096',   1960, 4096,  2, 32, 0.1,  'f32', 0, False, 400, 1, 1, (1, 40)),
    ('q-n1960-k32-dense',   1960, 4096,  2, 32, 2.0,  'f32', 0, False,   4, 1, 1, (40,)),
    ('q-n2048-k32-m2048',   2048, 2048,  2, 32, 0.126,'f32', 0, False, 400, 1, 1, (40,)),
    ('q-n1536-k16-m4096',   1536, 4096,  2, 16, 0.1,  'f32', 0, False, 400, 1, 1, (1, 40)),
    ('q-n1025-k16-f16',     1025, 2048,  2, 16, 0.1,  'f16', 0, False, 400, 1, 1, (40,)),
    ('q-n1024-k24-m1024',   1024, 1024,  2, 24, 0.1,  'f32', 0, False, 400, 1, 1, (40,)),
    # 判题 c6 实测形状（m=15232 / bn=40 ⇒ 每核 380 查询 = 12 个 qchunk）
    ('q-n1960-k32-m15232',  1960, 15232, 2, 32, 0.1,  'f32', 0, False, 400, 1, 1, (40,)),
    ('q-n1960-k16-m15232',  1960, 15232, 2, 16, 0.1,  'f32', 0, False, 400, 1, 1, (40,)),
    ('q-n1960-k32-m15232-d', 1960, 15232, 2, 32, 2.0, 'f32', 0, False,   4, 1, 1, (40,)),
    ('f-n512-k32-m2048',     512, 2048,  2, 32, 0.1,  'f32', 0, False, 400, 1, 1, (1, 40)),
    ('f-n780-k8-m2048',      780, 2048,  2,  8, 0.1,  'f32', 0, False, 400, 1, 1, (40,)),
    ('g-n4096-k32-m4096',   4096, 4096,  2, 32, 0.1,  'f32', 0, False, 400, 1, 1, (40,)),
    ('g-n6144-k32-m6144',   6144, 6144,  2, 32, 0.1,  'f32', 0, False, 400, 1, 1, (40,)),
    ('g-n7800-k16-m2048',   7800, 2048,  2, 16, 0.1,  'f32', 0, False, 400, 1, 1, (40,)),
    ('g-n7800-k32-dense',   7800, 2048,  2, 32, 2.0,  'f32', 0, False,   4, 1, 1, (40,)),
]


def parse_q7(err):
    d = {}
    for ln in (err or '').split('\n'):
        if ln.startswith('Q7 '):
            for it in ln[3:].split():
                kv = it.split('=', 1)
                if len(kv) == 2:
                    try:
                        d[kv[0]] = int(kv[1])
                    except ValueError:
                        pass
    return d


def main(argv):
    pkg = 'v2607-c6qtile'
    flt = ''
    rest = [a for a in argv[1:]]
    i = 0
    while i < len(rest):
        if rest[i] == '-k':
            flt = rest[i + 1]
            i += 2
        else:
            pkg = rest[i]
            i += 1
    print('=' * 122)
    print('[v2607_qgate] %s —— c6 真臂形状矩阵 + 插桩执行计数（golden = tools/radius_ref.py）' % pkg)
    print('=' * 122)
    exe, cdt = rs.build_exe(pkg)
    print('编译: OK  %.2f s  (%s)' % (cdt, os.path.basename(exe)))
    npass = nfail = 0
    warns = []
    for spec in CASES:
        name, n, m, d, k, r, dt, ign, same, hf, bx, by, bns = spec
        if flt and flt not in name:
            continue
        case = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7, nohit=False,
                          same=same, bx=bx, by=by, half=hf)[1]
        for bn in bns:
            out = os.path.join(OUTD, '%s__%s_b%d.txt' % (pkg, name, bn))
            t0 = time.monotonic()
            raw, err = ab.run(exe, case, out, bn)
            rd = time.monotonic() - t0
            q7 = parse_q7(err)
            if raw is None:
                print('%-20s b%-2d CRASH  %s' % (name, bn, (err or '')[-400:]))
                nfail += 1
                continue
            ok, msg, det = rs.cmp_gold(raw, case)
            npass += 1 if ok else 0
            nfail += 0 if ok else 1
            t4 = q7.get('t4', -1)
            nq = q7.get('coreNq', -1)
            want = bn if name.startswith('q-') else (0 if name.startswith('f-') else t4)
            nqok = (want == 0) or (nq == m)
            armok = (t4 == want)
            if not nqok:
                warns.append('%s b%d: Σnq=%d != m=%d' % (name, bn, nq, m))
            if not armok:
                warns.append('%s b%d: t4=%d 期望 %d' % (name, bn, t4, want))
            print('%-20s b%-2d %-5s t4=%-3d(期望%-2d) nq=%-6d %-5s na1/2/4=%-3d/%-3d/%-3d '
                  'ywin=%-4d yfb=%-3d %5.0f ms%s'
                  % (name, bn, 'PASS' if ok else 'FAIL', t4, want, nq, 'nqOK' if nqok else 'nqBAD',
                     q7.get('na1', 0), q7.get('na2', 0), q7.get('na4', 0),
                     q7.get('ywin', 0), q7.get('yfb', 0), rd * 1e3,
                     ('' if ok else ('  <= ' + msg + ' ' + (det or '')))))
    print('-' * 122)
    if warns:
        for w in warns:
            print('  WARN ' + w)
    print('用例 %d/%d PASS' % (npass, npass + nfail))
    print('RESULT: %s' % ('PASS' if nfail == 0 and not warns else 'FAIL'))
    return 0 if nfail == 0 and not warns else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
