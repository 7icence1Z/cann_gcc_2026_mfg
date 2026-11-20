# -*- coding: utf-8 -*-
# =====================================================================
# [gridtile] 覆盖与工作量仪表
#
# 两件事，都是"本地绿"到底绿在哪个分支上的证据：
#   ① 覆盖：ab.py 的 15 用例 × 3 配置里，v332 到底走了**网格臂**、**退化退回门控臂**、
#      还是**n<2048 的 v327 原路**？顺手统计每轮真正扫了几个块（早停生效没有）。
#   ② 工作量：网格臂实际做了多少次"点到查询距离"测试（g_npair），与标量上界 m·n 比，
#      得到**候选率** —— 这是 v332 全部收益的唯一来源，也是 DESIGN.md §1 表格的实测锚。
#
# 仪表是**文本补丁**注入的（不改待提交包）：
#   · 在 RadiusGridAdv 的 while 体首行 ++g_npair  ⇒ 每次"点被真正拿来算距离"的计数
#   · 在块循环体首行 ++g_nblk                      ⇒ 扫了多少块（早停 ⇒ 少于 n/NB）
#   · 在邻域枚举内选中非空格时 ++g_nrun            ⇒ 选了多少个"非空跑"
#   · 在退化 return false 前 fprintf DECLINE       ⇒ 退化判据有没有触发
#
# 用法：python -B build/research/gridtile/cov.py            # ① 覆盖（15 用例 × 3 配置）
#       python -B build/research/gridtile/cov.py big        # ② c4 级大 shape 的工作量
# =====================================================================
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ab  # noqa: E402

import numpy as np

GLOBALS = ('static long g_npair = 0; static long g_nblk = 0; static long g_nrun = 0;\n'
           'static long g_ndecl = 0; static long g_nvalid = 0;\n')


def instrument(core):
    core = GLOBALS + core
    p = '        const int64_t e = (int64_t)pm.GetValue((uint32_t)ccur);'
    assert core.count(p) == 1, ('RadiusGridAdv', core.count(p))
    core = core.replace(p, '        ++g_npair;\n' + p)
    p = '            const uint32_t nvu = (uint32_t)valid;'
    assert core.count(p) == 1, ('block loop', core.count(p))
    core = core.replace(p, p + '\n            ++g_nblk; g_nvalid += valid;')
    p = '                            if (b < e2) {\n                                cc[nrun] = b;'
    assert core.count(p) == 1, ('nrun', core.count(p))
    core = core.replace(p, '                            if (b < e2) {\n                                ++g_nrun;\n'
                           '                                cc[nrun] = b;')
    p = '                    if (qbase == qs0) { return false; }'
    assert core.count(p) == 1, ('decline', core.count(p))
    core = core.replace(p, '                    { ++g_ndecl; fprintf(stderr, "DECLINE nq=%d sumc=%ld\\n",'
                           ' (int)nq, (long)sumc); }\n' + p)
    p = '    return true;\n}\n\n#endif  // RADIUS_HAVE_VEC'
    assert core.count(p) == 1, ('grid end', core.count(p))
    core = core.replace(p, '    fprintf(stderr, "GRIDEND npair=%ld nblk=%ld nrun=%ld nvalid=%ld\\n",'
                           ' g_npair, g_nblk, g_nrun, g_nvalid);\n' + p)
    return core


def one(exe, casepath, out, bn, qblk):
    p = subprocess.run([exe, casepath, out, '0', str(bn), str(qblk), '0', '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    return p.returncode, (p.stderr or '')


def cover():
    core = instrument(ab.SIM.extract_core(ab.PKGS['v332'][0]))
    exe = ab.compose(core, True, 'cov_v332')
    casepath = os.path.join(HERE, '_cov_case.txt')
    lines = ['%-24s %4s %4s %-9s %6s %6s %7s %7s %8s' % (
        'case', 'bn', 'qblk', 'arm', 'blocks', 'runs', 'pairs', 'm*n', 'pairs%')]
    for name, case in ab.case_list():
        ab.REF.dump_case(case, casepath)
        n, m = case.x.shape[0], case.y.shape[0]
        for (bn, qblk) in ab.CFGS:
            rc, err = one(exe, casepath, os.path.join(HERE, '_cov_out.txt'), bn, qblk)
            npair = nblk = nrun = nvalid = 0
            decl = 0
            grided = ('GRIDEND' in err)
            for ln in err.split('\n'):
                if ln.startswith('npair=') or ln.startswith('GRIDEND npair='):
                    f = ln.split()
                    npair = int(f[-4].split('=')[1])
                    nblk = int(f[-3].split('=')[1])
                    nrun = int(f[-2].split('=')[1])
                    nvalid = int(f[-1].split('=')[1])
                if ln.startswith('DECLINE'):
                    decl += 1
            gate = 'A_calls=0' not in err
            if grided:
                arm = 'grid'
            elif decl or gate:
                arm = 'decline' if decl else 'gate'
            else:
                arm = 'v327-old'
            if n < 2048:
                arm = 'v327-old'
            tot = float(m) * n
            lines.append('%-24s %4d %4d %-9s %6d %6d %7d %7d %7.3f%%' % (
                name, bn, qblk, arm, nblk, nrun, npair, int(tot),
                100.0 * npair / tot if tot else 0.0))
    txt = '\n'.join(lines) + '\n'
    print(txt)
    with io.open(os.path.join(HERE, 'COVERAGE.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    return 0


# ---------------- ② c4 级大 shape：候选率实测 ----------------
def big_shape(name, n, m, d, k, mode, r, seed, kc=6, spread=0.4, center=100.0):
    rng = np.random.default_rng(seed)
    if mode == 'cluster':
        gx = ab.gx_cluster(rng, n, d, kc, spread, center)
        gy = ab.gx_cluster(rng, m, d, max(1, kc - 1), spread, center)
    else:
        gx = rng.uniform(-center, center, size=(n, d)).astype(np.float32)
        gy = rng.uniform(-center, center, size=(m, d)).astype(np.float32)
    return (name, ab.REF._mk_case(gx, gy, r, k, [0, n], [0, m], ignore_same=False, dtype='f32'))


def big():
    core = instrument(ab.SIM.extract_core(ab.PKGS['v332'][0]))
    exe = ab.compose(core, True, 'cov_big')
    casepath = os.path.join(HERE, '_cov_big_case.txt')
    # c4 真实 shape：n=131071、m≈7600、d=2、fp32；r 未知 ⇒ 对 r 扫几个量级看拐点
    lines = ['%-22s %5s %5s %7s %6s %8s %9s %8s' % (
        'case', 'r', 'arm', 'blocks', 'runs', 'pairs', 'm*n', 'pairs%')]
    for mode in ('cluster', 'uniform'):
        for r in (0.5, 2.0, 10.0, 40.0):
            nm, case = big_shape('c4like-%s-r%g' % (mode, r), 131071, 7600, 2, 64, mode, r, 7001)
            ab.REF.dump_case(case, casepath)
            rc, err = one(exe, casepath, os.path.join(HERE, '_cov_big_out.txt'), 40, 4)
            npair = nblk = nrun = 0
            for ln in err.split('\n'):
                if ln.startswith('GRIDEND npair='):
                    f = ln.split()
                    npair = int(f[-4].split('=')[1])
                    nblk = int(f[-3].split('=')[1])
                    nrun = int(f[-2].split('=')[1])
            decl = err.count('DECLINE')
            arm = 'grid' if 'GRIDEND' in err else ('decline' if decl else 'gate?')
            tot = float(case.y.shape[0]) * case.x.shape[0]
            lines.append('%-22s %5g %7s %7d %6d %8d %9d %7.3f%%' % (
                nm, r, arm, nblk, nrun, npair, int(tot), 100.0 * npair / tot))
    txt = '\n'.join(lines) + '\n'
    print(txt)
    with io.open(os.path.join(HERE, 'BIGCOUNT.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    return 0


if __name__ == '__main__':
    sys.exit(big() if (len(sys.argv) > 1 and sys.argv[1] == 'big') else cover())
