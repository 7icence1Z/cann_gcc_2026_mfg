# -*- coding: utf-8 -*-
"""c2/c8 路由取证（只读冻结文件，不写任何 `ops/radius/` 包）。

目的：`build/us4_sub6/C2C8_AUDIT.md` 要回答的是"c2/c8 今天到底走哪条机身、每核几次"，
不是"哪条臂应该更好"。⇒ 在 `RadiusRunRange` 的 10 个臂调用点各插一颗"认领计数器"，
并统计 `RadiusGridScan` 的入口次数 / Σ 查询数 / 点块数 / 查询×点块数（向量工作单元）。

注入方式同 `probe.py`：把 `if (RadiusX(...)) { return; }` 改写成
`if (RadiusX(...)) { ++claim; return; }` ⇒ 每核只有**真正认领**的那条臂 +1，
没认领的核会落到下一条臂，最后的落点一目了然（Σclaims == 核数）。
"""
import io
import os
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as rs  # noqa: E402

# ---- ① 驱动显式 SMALL_US = true（真机 µs 四格的实例化形态）----
_n = 0
_newfix = []
for _old, _new in rs.DRVFIX:
    _n += _new.count('RadiusRunRange<DD, FP16>')
    _newfix.append((_old, _new.replace('RadiusRunRange<DD, FP16>', 'RadiusRunRange<DD, FP16, true>')))
assert _n == 2, 'DRVFIX 命中 %d 次' % _n
rs.DRVFIX = _newfix

ARMS = ('THIN', 'CELLS', 'UBD', 'SEGVEC', 'T4F32', 'GRIDF32', 'VGF32',
        'T4F16', 'GRIDF16', 'VGF16', 'BLOCKED')
CNT = ''.join('static long long g_r_%s = 0, g_rq_%s = 0;\n' % (a.lower(), a.lower()) for a in ARMS)
rs.DECL += CNT + (
    'static long long g_gs_ent = 0, g_gs_nq = 0, g_gs_blk = 0, g_gs_qb = 0, g_gs_lane = 0;\n'
    'static long long g_gs_yrd = 0, g_gs_gm = 0, g_thin_rej = 0, g_waste = 0;\n'
)
_D = ''.join('    fprintf(stderr, "SORT %s=%%lld %%lld\\n", g_r_%s, g_rq_%s);\n'
             % (a.lower(), a.lower(), a.lower()) for a in ARMS)
rs.DUMP = rs.DUMP + (
    '\nnamespace { struct R2Dump { ~R2Dump() {\n'
    + _D +
    '    fprintf(stderr, "SORT gs_ent=%lld nq=%lld blk=%lld qb=%lld lane=%lld yrd=%lld gm=%lld rej=%lld waste=%lld\\n",\n'
    '        g_gs_ent, g_gs_nq, g_gs_blk, g_gs_qb, g_gs_lane, g_gs_yrd, g_gs_gm, g_thin_rej, g_waste);\n'
    '} } g_r2_dump; }\n'
)


def _claim(txt, arm):
    return (txt, txt.replace('{ return; }',
                             '{ __atomic_fetch_add(&g_r_%s, 1, __ATOMIC_RELAXED);'
                             ' __atomic_fetch_add(&g_rq_%s, (long long)(qs1 - qs0), __ATOMIC_RELAXED);'
                             ' return; }' % (arm, arm)))


SITES = [
    ('if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }', 'thin'),
    ('if (a.bx == 1 && a.by == 1 && armWorth &&\n'
     '            RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }', 'cells'),
    ('if (RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }', 'ubd'),
    ('if (RadiusRunSegVec<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }', 'segvec'),
    ('if (RadiusTile4Scan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }', 't4f32'),
    ('if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }', 'gridf32'),
    ('if (RadiusTile4Scan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }', 't4f16'),
    ('if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }', 'gridf16'),
]
rs.INJ = rs.INJ + [_claim(o, a) for o, a in SITES] + [
    # VecGateScan* 是 void 终止臂：本条上没有分支，走到即认领
    ('            RadiusVecGateScan<DD>(a, qs0, qs1, a0, b0, a1, b1);',
     '            __atomic_fetch_add(&g_r_vgf32, 1, __ATOMIC_RELAXED);'
     ' __atomic_fetch_add(&g_rq_vgf32, (long long)(qs1 - qs0), __ATOMIC_RELAXED);\n'
     '            RadiusVecGateScan<DD>(a, qs0, qs1, a0, b0, a1, b1);'),
    ('            RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);',
     '            __atomic_fetch_add(&g_r_vgf16, 1, __ATOMIC_RELAXED);'
     ' __atomic_fetch_add(&g_rq_vgf16, (long long)(qs1 - qs0), __ATOMIC_RELAXED);\n'
     '            RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);'),
    ('        RadiusRunRangeBlocked<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);',
     '        __atomic_fetch_add(&g_r_blocked, 1, __ATOMIC_RELAXED);'
     ' __atomic_fetch_add(&g_rq_blocked, (long long)(qs1 - qs0), __ATOMIC_RELAXED);\n'
     '        RadiusRunRangeBlocked<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);'),
    # ---- GridScan 内部：入口 / 点块 / 查询×点块 / lane / GM 标量 y 读 / 压实 ----
    ('    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);',
     '    __atomic_fetch_add(&g_gs_ent, 1, __ATOMIC_RELAXED);\n'
     '    __atomic_fetch_add(&g_gs_nq, (long long)(qs1 - qs0), __ATOMIC_RELAXED);\n'
     '    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);'),
    ('            const int64_t valid = ((hi - nbase) < NB) ? (hi - nbase) : NB;\n'
     '            const uint32_t nvu = (uint32_t)valid;',
     '            const int64_t valid = ((hi - nbase) < NB) ? (hi - nbase) : NB;\n'
     '            __atomic_fetch_add(&g_gs_blk, 1, __ATOMIC_RELAXED);\n'
     '            __atomic_fetch_add(&g_gs_lane, (long long)(((valid + 63) / 64) * 64), __ATOMIC_RELAXED);\n'
     '            const uint32_t nvu = (uint32_t)valid;'),
    ('                CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);',
     '                __atomic_fetch_add(&g_gs_qb, 1, __ATOMIC_RELAXED);\n'
     '                if ((int64_t)qct.GetValue((uint32_t)q) >= kk) {(void)__atomic_fetch_add(&g_waste, 1, __ATOMIC_RELAXED);}\n'
     '                CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);'),
    ('                    GatherMask(sel, ix.template ReinterpretCast<int32_t>(), mk8.template ReinterpretCast<uint32_t>(), true, nvu,',
     '                    __atomic_fetch_add(&g_gs_gm, 1, __ATOMIC_RELAXED);\n'
     '                    GatherMask(sel, ix.template ReinterpretCast<int32_t>(), mk8.template ReinterpretCast<uint32_t>(), true, nvu,'),
    ('                __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + (qbase + q) * DD;\n'
     '                qy0.SetValue((uint32_t)q, yf[0]);',
     '                __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + (qbase + q) * DD;\n'
     '                __atomic_fetch_add(&g_gs_yrd, 1, __ATOMIC_RELAXED);\n'
     '                qy0.SetValue((uint32_t)q, yf[0]);'),
    ('    const int64_t sLo = qs0 * kk;',
     '    __atomic_fetch_add(&g_thin_rej, 0, __ATOMIC_RELAXED);\n'
     '    const int64_t sLo = qs0 * kk;'),
]

R = 6.0
CASES = [
    # (标签, 形状, bn 列表)
    ('c2-a', dict(n=1024, m=448, d=2, k=32, ox=2, oy=2, dt='f32'), (14, 20, 40)),
    ('c2-b', dict(n=1024, m=40, d=2, k=32, ox=2, oy=2, dt='f32'), (14,)),
    ('c2-c', dict(n=2048, m=40, d=2, k=32, ox=2, oy=2, dt='f32'), (14,)),
    ('c2-d', dict(n=1024, m=40, d=2, k=8, ox=2, oy=2, dt='f32'), (14,)),
    ('c8-a', dict(n=1024, m=448, d=2, k=8, ox=1, oy=2, dt='f16'), (14, 40)),
    ('c8-b', dict(n=1024, m=40, d=2, k=8, ox=1, oy=2, dt='f16'), (14,)),
    ('c1-r', dict(n=1024, m=75, d=3, k=8, ox=1, oy=1, dt='f32'), (19,)),
]


def build_opt(pkg):
    core = rs.ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    missing = [t[0][:40] for t in rs.INJ if core.count(t[0]) != 1]
    rs.INJ = [t for t in rs.INJ if core.count(t[0]) == 1]
    exe, cdt = rs.build_exe(pkg, '_r2')
    return exe, missing, cdt


def main():
    path = os.path.join(ROOT, 'build', '_tmp_route2.txt')
    out = io.open(path, 'w', encoding='utf-8', newline='\n')
    pkgs = [('v2276-us4-d3gm-c2rev', 'v2276（现行 champion + D3GM + c2 回滚）'),
            ('v2136-c2-thin-unlock', 'v2136（segA 开启；c2 走薄核）')]
    try:
        for pkg, desc in pkgs:
            out.write('=' * 110 + '\n[%s] %s\n' % (pkg, desc))
            exe, miss, cdt = build_opt(pkg)
            out.write('  未匹配锚点 %d 个%s（编译 %.1f s）\n' % (len(miss), ('：' + str(miss[:3])) if miss else '', cdt))
            for tag, kw, bns in CASES:
                seed = (zlib.crc32((tag + pkg).encode('utf-8')) & 0xFFFF) + 7
                _, case = rs.ab.case_of(tag, kw['n'], kw['m'], kw['d'], kw['k'], R,
                                        ign=False, dtype=kw['dt'], seed=seed, nohit=False,
                                        same=False, bx=kw['ox'], by=kw['oy'], half=400)
                for bn in bns:
                    op = os.path.join(rs.OUTD, 'r2_%s_%s_b%d.txt' % (pkg[:5], tag, bn))
                    raw, err = rs.ab.run(exe, case, op, bn)
                    st = rs.parse_all(err or '')
                    gok, gmsg, _ = rs.cmp_gold(raw, case) if raw is not None else (False, 'CRASH', '')
                    claims = ' '.join('%s=%d/%d' % (a, st.get(a.lower(), 0), st.get('q_' + a.lower(), 0))
                                      for a in ARMS if st.get(a.lower(), 0))
                    out.write('  %-5s n%-5d m%-4d b%-2d %-4s | %s | gsent=%d gsnq=%d blk=%d qb=%d lane=%d yrd=%d gm=%d waste=%d | gold=%s\n'
                              % (tag, kw['n'], kw['m'], bn, 'RUN' if raw is not None else 'CRASH',
                                 claims or '(无认领⇒标量链)',
                                 st.get('gs_ent', 0), st.get('nq', 0), st.get('blk', 0),
                                 st.get('qb', 0), st.get('lane', 0), st.get('yrd', 0),
                                 st.get('gm', 0), st.get('waste', 0), 'OK' if gok else (gmsg + ' ' + (err or '')[-70:].replace('\n', ' '))))
    finally:
        out.close()
    sys.stdout.write(io.open(path, encoding='utf-8').read())


if __name__ == '__main__':
    main()
