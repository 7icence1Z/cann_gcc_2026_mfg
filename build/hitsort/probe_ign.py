# -*- coding: utf-8 -*-
"""`ignore_same_index`（L5438–5490）计数器探针 —— 只计数，不改包本体。

回答三个可测问题（全部真执行计数，不是推算）：
  ① 哪几格真进 L5452：计 `spOK && a.ignSame` 的**格数**、以及 `a.ignSame && !spOK` 的
     **被挡在门外的查询数**（后者 = 「有 ignSame 但这段代码根本没跑」）。
  ② 二分循环体实测迭代次数：`const float pv = u.ppj.GetValue(...)` 每执行一次 +1
     ⇒ `Σiter`、每次查询平均迭代数；同时给 `nb`（每格批宽）与 `real` 实测。
  ③ A/B 价的两端：二分端 = `Σiter`（UB 标量读，7.4 c/次）；罚链端 = 若回退
     `else`（L5473–5488）会发生的 `nb×Adds(al) + 5 ops(w)` —— 用同一夹具上的
     `al`/`nb`/`w` 实测值定价，不用估。

用法：python -X utf8 -B build/hitsort/probe_ign.py [包名] [bn]
"""
import io
import os
import re
import subprocess
import sys
import time
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab

PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2571-yub'
BN = int(sys.argv[2]) if len(sys.argv) > 2 else 40

DECL = (
    'static long long g_ig_qign = 0;\n'      # a.ignSame 为真的查询数
    'static long long g_ig_blocked = 0;\n'   # a.ignSame 真但 spOK 假 ⇒ 这段代码没跑
    'static long long g_ig_enter = 0;\n'     # 进 L5452（r2 < 1e29）的格数
    'static long long g_ig_else = 0;\n'      # 回退旧罚链（r2 >= 1e29）的格数
    'static long long g_ig_nb = 0;\n'        # 进 L5452 的格 Σnb
    'static long long g_ig_iter = 0;\n'      # 二分循环体总迭代次数
    'static long long g_ig_hit = 0;\n'       # pLane[ts] >= 0（qi 真在池里）
    'static long long g_ig_real = 0;\n'      # 进 L5452 的格 Σreal
    'static long long g_ig_sv = 0;\n'        # Σ SetValue 单 lane 屏蔽次数
    'static long long g_ig_core[64] = {0};\n'
    'static long long g_ig_nb_h[24] = {0};\n'
    'static long long g_ig_iter_h[32] = {0};\n'   # 每次查询迭代数 -> 次数
)

HELPER = (
    'static inline void IgEnter(int32_t bid, long long nb, long long real) {\n'
    '    __atomic_fetch_add(&g_ig_enter, 1, __ATOMIC_RELAXED);\n'
    '    __atomic_fetch_add(&g_ig_core[(bid >= 0 && bid < 64) ? bid : 63], 1, __ATOMIC_RELAXED);\n'
    '    __atomic_fetch_add(&g_ig_nb, nb, __ATOMIC_RELAXED);\n'
    '    __atomic_fetch_add(&g_ig_real, real, __ATOMIC_RELAXED);\n'
    '    if (nb >= 0 && nb < 24) { __atomic_fetch_add(&g_ig_nb_h[nb], 1, __ATOMIC_RELAXED); }\n'
    '}\n'
    'static inline void IgIter(void) { __atomic_fetch_add(&g_ig_iter, 1, __ATOMIC_RELAXED); }\n'
    'static inline void IgQIgn(void) { __atomic_fetch_add(&g_ig_qign, 1, __ATOMIC_RELAXED); }\n'
    'static inline void IgBlocked(void) { __atomic_fetch_add(&g_ig_blocked, 1, __ATOMIC_RELAXED); }\n'
    'static inline void IgElse(void) { __atomic_fetch_add(&g_ig_else, 1, __ATOMIC_RELAXED); }\n'
    'static inline void IgHit(void) { __atomic_fetch_add(&g_ig_hit, 1, __ATOMIC_RELAXED); }\n'
)

DUMP = (
    '\nnamespace { struct IgDump { ~IgDump() {\n'
    '    fprintf(stderr, "IG qign=%lld blocked=%lld enter=%lld else=%lld nb=%lld iter=%lld hit=%lld real=%lld sv=%lld\\n",\n'
    '        g_ig_qign, g_ig_blocked, g_ig_enter, g_ig_else, g_ig_nb, g_ig_iter, g_ig_hit, g_ig_real, g_ig_sv);\n'
    '    fprintf(stderr, "IGH core");\n'
    '    for (int i = 0; i < 40; ++i) { fprintf(stderr, " %d:%lld", i, g_ig_core[i]); }\n'
    '    fprintf(stderr, "\\nIGH nb");\n'
    '    for (int i = 0; i < 24; ++i) { fprintf(stderr, " %d:%lld", i, g_ig_nb_h[i]); }\n'
    '    fprintf(stderr, "\\nIGH iter");\n'
    '    for (int i = 0; i < 32; ++i) { fprintf(stderr, " %d:%lld", i, g_ig_iter_h[i]); }\n'
    '    fprintf(stderr, "\\n");\n'
    '} } g_ig_dump; }\n'
)

# ---- 锚点（每条在父包里唯一；上一步已用 python 数过出现次数） ----
INJ = [
    # a.ignSame 的门：进来就记一次「有 ignSame 的查询」，否则 spOK 假 ⇒ 这段代码根本没跑
    ('if (spOK && a.ignSame) {',
     'if (a.ignSame) { IgQIgn(); }\n'
     '                    if ((!spOK) && a.ignSame) { IgBlocked(); }\n'
     '                    if (spOK && a.ignSame) {'),
    # L5452 的二分臂：进格计数 + Σnb/Σreal
    ('if (a.r2 < 1.0e29f) {',
     'if (a.r2 < 1.0e29f) { IgEnter((int32_t)a.bid, (long long)nb, (long long)real);'),
    # 二分循环体：每取一次 mid 记一次迭代
    ('const float pv = u.ppj.GetValue((uint32_t)mid);',
     'IgIter(); const float pv = u.ppj.GetValue((uint32_t)mid);'),
    # 命中 lane（qi 真在池里）
    ('if (pLane[ts] >= 0)',
     'if (pLane[ts] >= 0) { IgHit(); } if (pLane[ts] >= 0)'),
    # 单 lane 屏蔽写（要精确量 SetValue 次数，用 pLane 循环里的 SetValue 作锚点）
    ('dB.SetValue((uint32_t)(ts * as + pLane[ts]), 3.0e38f);',
     'dB.SetValue((uint32_t)(ts * as + pLane[ts]), 3.0e38f); __atomic_fetch_add(&g_ig_sv, 1, __ATOMIC_RELAXED);'),
    # 回退罚链（r2 >= 1e29 才走）：用 Muls(-1e30) 作签名
    ('Muls(tB, tB, -1.0e30f, (uint32_t)w);',
     'IgElse(); Muls(tB, tB, -1.0e30f, (uint32_t)w);'),
]


def build_exe(pkg):
    """与 probe.py 同一套 TU 组装方式（shim 排序计数器改 thread_local 只为不串味，本探针不读它）。"""
    shim2, nsub = re.subn(r'static long long (g_(?:sort32|mrgsort)_(?:calls|pairs))\s*=\s*0;',
                          r'static thread_local long long \1 = 0;', RS.SHIMTXT)
    assert nsub == 4, 'shim 计数器改写命中 %d 处（应为 4）' % nsub
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in INJ:
        n = core.count(old)
        assert n == 1, '插桩锚点命中 %d 次: %s' % (n, old[:80])
        core = core.replace(old, new)
    parts = [
        '// auto (build/hitsort/probe_ign.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL + RS.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', RS.SHIMBASE, shim2,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        HELPER,
        core, RS.RUNTIME, drv + DUMP + RS.DUMP,
    ]
    tag = '_ig_' + pkg
    tu = os.path.join(RS.OUTD, '_tu%s.cpp' % tag)
    exe = os.path.join(RS.OUTD, '_%s.exe' % tag)
    os.makedirs(RS.OUTD, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败')
    return exe, time.monotonic() - t0


# name, n, m, d, k, r, dtype, ign, same, half
CASES = [
    ('c4-ign0-half265', 24025, 7585, 2, 64, 6.0, 'f32', 0, False, 265),   # 对照：ign=0 ⇒ 进门计数必须为 0
    ('c4-ign1-half265', 24025, 7585, 2, 64, 6.0, 'f32', 1, False, 265),   # 判题密度 + 剔除打开
    ('c4-ign1-half136', 24025, 7585, 2, 64, 6.0, 'f32', 1, False, 136),   # 稠密（real 更大 ⇒ 迭代更多）
    ('c4-ign1-half400', 24025, 7585, 2, 64, 6.0, 'f32', 1, False, 400),   # 家族密度对照
]


def main():
    exe, cdt = build_exe(PKG)
    print('=' * 110)
    print('[ign probe] %s  bn=%d  编译 %.1f s' % (PKG, BN, cdt))
    print('=' * 110)
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        c = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                       seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                       same=same, bx=1, by=1, half=half)[1]
        out = os.path.join(RS.OUTD, 'ig_%s.txt' % name)
        t0 = time.monotonic()
        raw, err = ab.run(exe, c, out, BN)
        rd = time.monotonic() - t0
        if raw is None:
            print('%s  CRASH %s' % (name, (err or '')[-200:]))
            continue
        ok, msg, det = RS.cmp_gold(raw, c)
        st = RS.parse_all(err)
        hists = {}
        for ln in (err or '').split('\n'):
            if ln.startswith('IG '):
                for it in ln[3:].split():
                    kv = it.split('=', 1)
                    if len(kv) == 2:
                        st[kv[0]] = int(kv[1])
            elif ln.startswith('IGH '):
                toks = ln[4:].split()
                hists[toks[0]] = [int(t.split(':', 1)[1]) for t in toks[1:]]
        qign = st.get('qign', 0)
        blocked = st.get('blocked', 0)
        enter = st.get('enter', 0)
        nb = st.get('nb', 0)
        it = st.get('iter', 0)
        hit = st.get('hit', 0)
        real = st.get('real', 0)
        sv = st.get('sv', 0)
        coreh = hists.get('core', [0] * 40)
        nbh = hists.get('nb', [0] * 24)
        print('')
        print('--- %s  (half=%d, ign=%d) ---  %s  csrok=%d/%d  %.0f ms' % (
            name, half, ign, 'PASS' if ok else 'FAIL',
            st.get('csrok', 0), BN, rd * 1e3))
        print('    ① a.ignSame 为真的查询 %d 条；其中被 spOK 挡在门外的 %d 条；真进 L5452 的**格** %d 个'
              '（每核 mean %.2f  min %d  max %d）' % (
                  qign, blocked, enter, (float(enter) / BN) if BN else 0,
                  min(coreh) if coreh else 0, max(coreh) if coreh else 0))
        print('       Σnb=%d  Σreal=%d  ⇒ 每格 nb̄=%.3f  real̄=%.2f  （nb 直方图 %s）' % (
            nb, real, (float(nb) / enter) if enter else 0.0,
            (float(real) / enter) if enter else 0.0, nbh[:20]))
        print('    ② 二分循环体实测总迭代 %d 次；每格 %.3f 次；**每条查询 %.4f 次**（分母 = 该格查询数）' % (
            it, (float(it) / enter) if enter else 0.0,
            (float(it) / nb) if nb else 0.0))
        print('       qi 真在池里的次数（pLane>=0）%d；实际 SetValue 屏蔽写 %d 次' % (hit, sv))
        print('       ⇒ 二分端实价 = %d × 7.4 c（UB 标量读）= %.1f c/格 = %.2f c/查询' % (
            it, it * 7.4, (it * 7.4 / nb) if nb else 0.0))
        print('    ③ 罚链端（若回退 else 分支）：nb̄ %.3f × po(al) + 5 × po(w) 在本夹具上的价见 run_all 复算' % (
            (float(nb) / enter) if enter else 0.0,))
        print('       回退分支（r2>=1e29）执行格数 = %d' % st.get('else', 0))


if __name__ == '__main__':
    main()
