# -*- coding: utf-8 -*-
"""v2276-us4-d3gm-c2rev 的薄路径取证（只读冻结文件，不写任何 `ops/radius/` 包）。

为什么必须另建探针：`build/v2202_suite/run_suite.py` 的 RUNTIME 里是
`RadiusRunRange<DD, FP16>(av[bid])`，`SMALL_US` 取默认模板实参 **false**
⇒ `if constexpr (SMALL_US)` 的 `RadiusSmallDirect` 薄机身**一次都不跑**，
而那正是本包唯一改动所在（D=3 解交错）= 34/34 全绿对本包**零覆盖**。

本探针把驱动显式实例化成 `RadiusRunRange<DD, FP16, true>`，并插 6 颗计数器：
  thin_ent / thin_rej / thin_ok / runseg  —— 路由（c2 回滚的证据）
  d3gm                                   —— D=3 掩码式解交错 `GatherMask(c0,…,mk3,…)` 真执行次数
  tail                                   —— 掩码尾字清零分支（`nacnt % 32 != 0`）真执行次数
覆盖：c1/c7（D=3）在 n=512/1000/1024/1032/2048 下（含触发尾字清零的 n），
      以及 c2/c8（D=2）在 bn=1/19/20/40 下。每组输出与 golden 逐字节比对。
"""
import io
import os
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as rs  # noqa: E402

# ---- ① 驱动改成显式 SMALL_US = true ----
_n = 0
_newfix = []
for _old, _new in rs.DRVFIX:
    _n += _new.count('RadiusRunRange<DD, FP16>')
    _newfix.append((_old, _new.replace('RadiusRunRange<DD, FP16>', 'RadiusRunRange<DD, FP16, true>')))
assert _n == 2, 'DRVFIX 里 `RadiusRunRange<DD, FP16>` 命中 %d 次（期望 2）' % _n
rs.DRVFIX = _newfix

# ---- ② 计数器 ----
rs.DECL += (
    'static long long g_v2276_thin_ent = 0;\n'
    'static long long g_v2276_thin_rej = 0;\n'
    'static long long g_v2276_thin_ok  = 0;\n'
    'static long long g_v2276_runseg   = 0;\n'
    'static long long g_v2276_d3gm     = 0;\n'
    'static long long g_v2276_tail     = 0;\n'
    'static long long g_v2276_nqm      = 0;\n'
)
rs.DUMP = rs.DUMP + (
    '\nnamespace { struct V2276Dump { ~V2276Dump() {\n'
    '    fprintf(stderr, "SORT thin_ent=%lld rej=%lld thin_ok=%lld runseg=%lld d3gm=%lld tail=%lld nqm=%lld\\n",\n'
    '        g_v2276_thin_ent, g_v2276_thin_rej, g_v2276_thin_ok, g_v2276_runseg,\n'
    '        g_v2276_d3gm, g_v2276_tail, g_v2276_nqm);\n'
    '} } g_v2276_dump; }\n'
)
rs.INJ = rs.INJ + [
    ('    if (!((!a.seg) || (a.bx == 1) || segA) || n < 64',
     '    if (a.seg && (a.bx > 1)) { __atomic_fetch_add(&g_v2276_thin_ent, 1, __ATOMIC_RELAXED); }\n'
     '    if (!((!a.seg) || (a.bx == 1) || segA) || n < 64'),
    ('        a.m >= 16777215) {\n        return false;',
     '        a.m >= 16777215) {\n'
     '        __atomic_fetch_add(&g_v2276_thin_rej, 1, __ATOMIC_RELAXED);\n'
     '        return false;'),
    ('    const int64_t sLo = qs0 * kk;',
     '    __atomic_fetch_add(&g_v2276_thin_ok, 1, __ATOMIC_RELAXED);\n'
     '    __atomic_fetch_add(&g_v2276_nqm, (long long)(qs1 - qs0), __ATOMIC_RELAXED);\n'
     '    const int64_t sLo = qs0 * kk;'),
    ('    const int64_t msk = FP16 ? ((DD == 3) ? 15 : 7) : ((DD == 3) ? 7 : 3);',
     '    __atomic_fetch_add(&g_v2276_runseg, 1, __ATOMIC_RELAXED);\n'
     '    const int64_t msk = FP16 ? ((DD == 3) ? 15 : 7) : ((DD == 3) ? 7 : 3);'),
    # D=3 掩码式解交错（只在本包存在；v2265/v2266 这条锚点不存在 ⇒ 会被下面的 OPT 跳过）
    ('        GatherMask(c0.template ReinterpretCast<int32_t>(), rawI, mk3.template ReinterpretCast<uint32_t>(),',
     '        __atomic_fetch_add(&g_v2276_d3gm, 1, __ATOMIC_RELAXED);\n'
     '        GatherMask(c0.template ReinterpretCast<int32_t>(), rawI, mk3.template ReinterpretCast<uint32_t>(),'),
    ('            const int32_t keep = (int32_t)((1u << lb) - 1u);',
     '            __atomic_fetch_add(&g_v2276_tail, 1, __ATOMIC_RELAXED);\n'
     '            const int32_t keep = (int32_t)((1u << lb) - 1u);'),
]

# ---- ③ 用例矩阵 ----
R = 6.0
D3_NS = (512, 1000, 1024, 1032, 2048)
CASES = []
for nm, dt in (('c1thin-d3k8-f32', 'f32'), ('c7thin-d3k8-f16', 'f16')):
    for n in D3_NS:
        CASES.append((nm, dict(n=n, m=75, d=3, k=8, dtype=dt, bx=1, by=1, half=400), (20,)))
    for bn in (1, 19, 40):
        CASES.append((nm, dict(n=1024, m=75, d=3, k=8, dtype=dt, bx=1, by=1, half=400), (bn,)))
for nm, dt, m in (('c1thin-d3k16-f32', 'f32', 40), ('c7thin-d3k16-f16', 'f16', 40)):
    for n in (1000, 2048):
        CASES.append((nm, dict(n=n, m=m, d=3, k=16, dtype=dt, bx=1, by=1, half=200), (20,)))
CASES.append(('c2thin-d2k32-f32-bx2by2',
              dict(n=1024, m=448, d=2, k=32, dtype='f32', bx=2, by=2, half=400), (1, 19, 20, 40)))
CASES.append(('c8thin-d2k8-f16-by2',
              dict(n=1024, m=40, d=2, k=8, dtype='f16', bx=1, by=2, half=400), (1, 19, 20, 40)))

PKGS = [('v2266-c2-revert', 'D3GM 之前（= v2265 + c2 回滚）'),
        ('v2276-us4-d3gm-c2rev', '本包（+ D=3 周期 3 GatherMask）'),
        ('v2263-us4-d3gm', '另一支血统（v2221+D3GM），只作 D3GM 语义交叉验证')]


ALLINJ = list(rs.INJ)


def build_opt(pkg, tag):
    """只保留在该包 core 里命中 1 次的锚点（`d3gm`/`tail` 只在本包存在）。"""
    core = rs.ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    rs.INJ = [t for t in ALLINJ if core.count(t[0]) == 1]
    return rs.build_exe(pkg, tag)


def run_pkg(pkg, out, rawmap, cdtbox):
    exe, cdt = build_opt(pkg, '_p2276')
    cdtbox[0] += cdt
    out.write('  [%s] 编译 OK %.1f s\n' % (pkg, cdt))
    for name, kw, bns in CASES:
        seed = (zlib.crc32((name + str(kw['n'])).encode('utf-8')) & 0xFFFF) + 7
        _, case = rs.ab.case_of(name, kw['n'], kw['m'], kw['d'], kw['k'], R,
                                ign=False, dtype=kw['dtype'], seed=seed, nohit=False,
                                same=False, bx=kw['bx'], by=kw['by'], half=kw['half'])
        for bn in bns:
            op = os.path.join(rs.OUTD, 'p2276_%s_n%d_b%d.txt' % (name, kw['n'], bn))
            raw, err = rs.ab.run(exe, case, op, bn)
            st = rs.parse_all(err or '')
            ok = raw is not None
            gok, gmsg, _ = rs.cmp_gold(raw, case) if ok else (False, 'CRASH', '')
            rawmap[(name, kw['n'], bn)] = raw
            out.write('  %-22s n%-5d b%-2d %-5s ent=%-3d rej=%-3d ok=%-3d runseg=%-3d d3gm=%-3d tail=%-2d Snq=%-4d gold=%s\n'
                      % (name, kw['n'], bn, 'RUN' if ok else 'CRASH',
                         st.get('thin_ent', 0), st.get('rej', 0), st.get('thin_ok', 0),
                         st.get('runseg', 0), st.get('d3gm', 0), st.get('tail', 0), st.get('nqm', 0),
                         'OK' if gok else (gmsg + ' | ' + (err or '')[-90:].replace('\n', ' '))))


def main():
    path = os.path.join(ROOT, 'build', '_tmp_v2276_probe.txt')
    out = io.open(path, 'w', encoding='utf-8', newline='\n')
    out.write('=' * 118 + '\n')
    out.write('[v2276 薄路径取证] 驱动 = `RadiusRunRange<DD, FP16, true>`（真机 µs 四格的实例化形态）\n')
    out.write('  计数器 thin_ent/rej/thin_ok/runseg = 路由；d3gm = D=3 掩码式解交错真执行；tail = 掩码尾字清零真执行\n')
    out.write('  用例 %d 条 × bn 子档，共 %d 次跑；每格与 golden 逐字节比对\n'
              % (len(CASES), sum(len(c[2]) for c in CASES)))
    out.write('=' * 118 + '\n')
    maps = {}
    cdtb = [0.0]
    try:
        for pkg, tag in PKGS:
            out.write('---- %s ：%s ----\n' % (pkg, tag))
            m = {}
            run_pkg(pkg, out, m, cdtb)
            maps[pkg] = m
        base, new = maps['v2266-c2-revert'], maps['v2276-us4-d3gm-c2rev']
        out.write('-' * 118 + '\n')
        same = diff = miss = 0
        for k in base:
            if base[k] is None or new.get(k) is None:
                out.write('  缺输出 %-22s n%d b%d\n' % k)
                miss += 1
            elif base[k] == new[k]:
                same += 1
            else:
                out.write('  ✗ 输出不同 %-22s n%d b%d (%d vs %d tok)\n'
                          % (k[0], k[1], k[2], len(base[k].split()), len(new[k].split())))
                diff += 1
        out.write('v2276 vs v2266 逐字节: 相同 %d / 不同 %d / 缺 %d（共 %d 组）\n'
                  % (same, diff, miss, len(base)))
        alt = maps['v2263-us4-d3gm']
        s2 = sum(1 for k in base if base[k] is not None and alt.get(k) == base[k])
        out.write('v2263(另一支血统) vs v2266 逐字节: 相同 %d / 共 %d 组\n' % (s2, len(base)))
        out.write('总编译 %.1f s\n' % cdtb[0])
    finally:
        out.close()
    sys.stdout.write(io.open(path, encoding='utf-8').read())


if __name__ == '__main__':
    main()
