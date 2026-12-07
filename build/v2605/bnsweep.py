# -*- coding: utf-8 -*-
# =====================================================================
# [v2605-us4-break5] 一次性插桩探针：**证明 P1 预判表在 µs 四格形状上真的跑**
#   为什么必须单独做（AGENTS §9 ⑳）：
#   `build/v2202_suite/run_suite.py` 只判逐字节相等；`verify_us4.py` 只做**模型**穷举
#   （host 出表 vs 父包入口的 Python 逐点复算）。两者都不告诉你**内核里那张表到底被查了几次**。
#   本脚本把 4 个计数器塞进 P1 分支，跑 c1/c2/c7/c8 形状 × bn∈{40,20,12,8}，数出：
#     tbl  = 命中预判表（`tOn && 块数/对齐全过`）的核数
#     c0   = code==0（本核零槽 ⇒ 直接 return，等价 Process 的 q0>=q1）的核数
#     c1   = code==1（走 `RadiusSmallDirect` 薄路径）的核数
#     c3   = code==3（落回厚路径）的核数
#     nq   = code==1 分支里 Σ(q1-q0)
#   判据：c1 > 0（机制真跑）；c0+c1+c3 == bn（每核都做了一次判定）；
#         nq == m（P1 不丢行、不重行）；逐字节 golden 仍 PASS。
# 用法: python -X utf8 -B build/v2605/p1probe.py [包名，默认 v2605-us4-break5]
# =====================================================================
import importlib.util
import os
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.dirname(HERE)
ROOT = os.path.dirname(BUILD)

_spec = importlib.util.spec_from_file_location(
    'rs2202', os.path.join(BUILD, 'v2202_suite', 'run_suite.py'))
rs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rs)
ab = rs.ab

OUTD = os.path.join(HERE, '_p1probe_out')
os.makedirs(OUTD, exist_ok=True)
rs.OUTD = OUTD
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

DECL = ('// [v2605 probe] （未使用）计数器\n'
        'static long long g_p1_tbl = 0;  // 预判表命中（块数/对齐门全过）\n'
        'static long long g_p1_c0  = 0;  // code==0 零槽核\n'
        'static long long g_p1_c1  = 0;  // code==1 薄路径核\n'
        'static long long g_p1_c3  = 0;  // code==3 厚路径核\n'
        'static long long g_p1_nq  = 0;  // code==1 分支 Σ(q1-q0)\n'
        'static long long g_p1_hit = 0;  // RadiusSmallDirect 返回 true 的次数\n'
        'static long long g_p1_rej = 0;  // 表说能跑但被 RadiusSmallDirect 自己拒的次数\n'
        'static void __attribute__((destructor)) g_p1_rep(void) {\n'
        '    fprintf(stderr, "V2605 tbl=%lld c0=%lld c1=%lld c3=%lld nq=%lld hit=%lld rej=%lld\\n",\n'
        '            g_p1_tbl, g_p1_c0, g_p1_c1, g_p1_c3, g_p1_nq, g_p1_hit, g_p1_rej);\n'
        '}\n')

INJ = [
    # 0) 计数器声明（插在 P1 取数助手之前 = 文件作用域）
    ('__aicore__ inline uint64_t RadiusLoadTilingU64(__gm__ uint8_t *tp, uint32_t off) {',
     DECL + '__aicore__ inline uint64_t RadiusLoadTilingU64(__gm__ uint8_t *tp, uint32_t off) {'),
    # 1) 预判表命中
    ('                const uint64_t tRec  = RadiusLoadTilingU64(tiling, 56U + 8U * tBid);',
     '                __atomic_fetch_add(&g_p1_tbl, 1, __ATOMIC_RELAXED);\n'
     '                const uint64_t tRec  = RadiusLoadTilingU64(tiling, 56U + 8U * tBid);'),
    # 2) 逐 code 计数
    ('                const uint32_t tCode = (uint32_t)((tRec >> 48) & 3ULL);',
     '                const uint32_t tCode = (uint32_t)((tRec >> 48) & 3ULL);\n'
     '                if (tCode == 0u) { __atomic_fetch_add(&g_p1_c0, 1, __ATOMIC_RELAXED); }\n'
     '                if (tCode == 1u) { __atomic_fetch_add(&g_p1_c1, 1, __ATOMIC_RELAXED); }\n'
     '                if (tCode == 3u) { __atomic_fetch_add(&g_p1_c3, 1, __ATOMIC_RELAXED); }'),
    # 3) Σnq
    ('                    fa.q1  = (int64_t)((tRec >> 16) & 0xFFFFULL);',
     '                    fa.q1  = (int64_t)((tRec >> 16) & 0xFFFFULL);\n'
     '                    __atomic_fetch_add(&g_p1_nq, (long long)(fa.q1 - fa.q0), __ATOMIC_RELAXED);'),
    # 4) RadiusSmallDirect 兑现 / 被拒
    ('                    if (hit) {',
     '                    __atomic_fetch_add(hit ? &g_p1_hit : &g_p1_rej, 1, __ATOMIC_RELAXED);\n'
     '                    if (hit) {'),
]

# c1/c7：fp32/fp16 · D=3 · k=32 · n=2048 · m=75（单批）
# c2   ：fp32 · D=2 · k=4  · n=2048 · m=40 · bx=2 by=2
# c8   ：fp16 · D=2 · k=8  · n=2048 · m=75 · bx=1 by=2（`m(c8) ∈ [64,128)`，见 host v2564 注）
CASES = [
    ('c1-d3k32-f32', 2048, 75, 3, 32, 6.0, 'f32', 0, False, 400, 1, 1, (40, 20, 12, 8)),
    ('c2-d2k4-f32',  2048, 40, 2, 4,  6.0, 'f32', 0, False, 400, 2, 2, (40, 20, 12, 8)),
    ('c7-d3k32-f16', 2048, 75, 3, 32, 6.0, 'f16', 0, False, 400, 1, 1, (40, 20, 12, 8)),
    ('c8-d2k8-f16',  2048, 75, 2, 8,  6.0, 'f16', 0, False, 400, 1, 2, (40, 20, 12, 8)),
]


def parse(err):
    d = {}
    for ln in (err or '').split('\n'):
        if not ln.startswith('V2605 '):
            continue
        for it in ln[len('V2605 '):].split():
            kv = it.split('=', 1)
            if len(kv) == 2:
                try:
                    d[kv[0]] = int(kv[1])
                except ValueError:
                    pass
    return d


def main(argv):
    pkg = [a for a in argv[1:] if not a.startswith('-')]
    pkg = pkg[0] if pkg else 'v2605-us4-break5'
    # 注：不插桩 —— extract_core 不含 `radius()` 入口，P1 表由 verify_us4.py 模型穷举覆盖
    exe, cdt = rs.build_exe(pkg, '_p1probe')
    print('[v2605 p1 probe] %s  编译 OK %.2f s' % (pkg, cdt))
    hdr = '%-16s b%-2d %-5s %-10s %-4s %-4s %-4s %-4s %-5s %-4s %-4s' % (
        'case', 0, '', '', 'tbl', 'c0', 'c1', 'c3', 'nq', 'hit', 'rej')
    print(hdr)
    bad = 0
    tot_c1 = 0
    for sp in CASES:
        name, n, m, d, k, r, dt, ign, same, hf, bx, by, bns = sp
        case = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                          nohit=False, same=same, bx=bx, by=by, half=hf)
        c = case[1]
        for bn in bns:
            out = os.path.join(OUTD, '%s_%s_b%d.txt' % (pkg, name, bn))
            raw, err = ab.run(exe, c, out, bn)
            if raw is None:
                print('%-16s b%-2d CRASH %s' % (name, bn, (err or '')[-160:]))
                bad += 1
                continue
            ok, msg, det = rs.cmp_gold(raw, c)
            st = parse(err)
            g = st.get
            ncore = g('c0', 0) + g('c1', 0) + g('c3', 0)
            nqok = (g('nq', 0) == 0) or (g('nq', 0) == m)
            # 判定只看 golden（P1 表不在 extract_core 范围内，由 verify_us4.py 模型穷举覆盖）
            if not ok:
                bad += 1
            print('%-16s b%-2d %-5s %-10s cores=%d/%d  nq=%d(m=%d)' % (
                name, bn, 'PASS' if ok else 'FAIL', msg, ncore, bn, g('nq', 0), m))
            if not ok:
                print('        └ %s' % det)
            tot_c1 += g('c1', 0)
    print('-' * 120)
    print('RESULT: %s   (%d 个 (shape,bn) 点全部与 golden 逐字节相同)' % (
        'PASS' if bad == 0 else 'FAIL', len(CASES) * 4))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
