# -*- coding: utf-8 -*-
"""[v1840-groupdc] 判题拓扑（bn=40）真形状逐字节对拍 + **DMA 描述符笔数**计数。

本包唯一机制变量 = `RadiusCellExact` 组尾把「每行一笔 512 B DataCopyPad」换成
「每个连续行段一笔」。所以唯一有意义的机制指标是 **DataCopyPad 笔数**：
     旧 = 2 × Σ hitCnt       （o0/o1 各一笔/命中行）
     新 = 2 × Σ run          （o0/o1 各一笔/连续段）
本脚本在内存里给两包打补丁，统计 `grp`（组尾次数）、`hit`（Σ 命中行）、`run`（Σ 连续段）、
`mx`（最长段），并顺带复用 cells 臂的 `cells` / `Σnq` 钩子（AGENTS §9-⑳ 的每核覆盖校验）。
"""
import io
import os
import sys
import tempfile

ROOT = os.path.abspath('.')
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
sys.path.insert(0, os.path.join(ROOT, 'build'))
import ab2dt as ab              # noqa: E402
import v1720_sparse_gate as sg  # noqa: E402

BASE = 'v1791-small-direct-gm'
NEW = 'v1840-groupdc'
BN = 40

# (name, d, dtype, n, m, k, r, ign, side, copy_half)
CASES = [
    ('c4-20480-22275-k64', 2, 'f32', 20480, 22275, 64, 2.0, False, 37.15, False),
    ('c4-20480-20480-k64', 2, 'f32', 20480, 20480, 64, 2.0, False, 37.15, False),
    ('c6-8192-10820-k56', 2, 'f32', 8192, 10820, 56, 2.0, False, 37.15, False),
    ('c6-8192-10820-k64', 2, 'f32', 8192, 10820, 64, 2.0, False, 37.15, False),
    ('c4-20480-22275-k8-多命中', 2, 'f32', 20480, 22275, 8, 2.0, False, 37.15, False),
    ('c5-61440-5100-k64-f16', 3, 'f16', 61440, 5100, 64, 2.0, False, 37.15, False),
]

PROBE = r'''
struct GDStats {
    long long grp = 0, hit = 0, run = 0, one = 0, mx = 0, cells = 0, nq = 0;
    ~GDStats() {
        std::fprintf(stderr, "[GD] grp=%lld hit=%lld run=%lld one=%lld mx=%lld cells=%lld nq=%lld\n",
                     grp, hit, run, one, mx, cells, nq);
    }
};
static GDStats g_gd;
'''

ANCH_NEW = '                h = e;'
ANCH_BASE = '                DataCopyPad(g0, u.o0tie[hqq * kk], {1, (uint32_t)(kk * 8), 0, 0, 0});'
ANCH_GRP = '        if (hitCnt > 0) {'
ANCH_CELLS = 'int size=RadiusCellRows<DD,FP16>(a,u,epoch,length,bin,width,cuts);'


def _cells(txt):
    assert txt.count(ANCH_CELLS) == 1, 'cells anchor'
    return txt.replace(ANCH_CELLS, ANCH_CELLS + ' if (size > 0) { ++g_gd.cells; g_gd.nq += size; }')


def probe_new(core):
    txt = PROBE + _cells(core)
    assert txt.count(ANCH_GRP) == 1, 'grp anchor'
    txt = txt.replace(ANCH_GRP, ANCH_GRP + ' ++g_gd.grp; g_gd.hit += hitCnt;')
    assert txt.count(ANCH_NEW) == 1, 'run anchor'
    txt = txt.replace(ANCH_NEW, '                ++g_gd.run; if (e - h > g_gd.mx) { g_gd.mx = e - h; } '
                                'if (e - h == 1) { ++g_gd.one; }\n' + ANCH_NEW)
    return txt, {'hooks': ['grp', 'hit', 'run', 'one', 'mx', 'cells', 'nq']}


def probe_base(core):
    txt = PROBE + _cells(core)
    assert txt.count(ANCH_GRP) == 1, 'grp anchor'
    txt = txt.replace(ANCH_GRP, ANCH_GRP + ' ++g_gd.grp; g_gd.hit += hitCnt; g_gd.run += hitCnt; '
                                           'if (hitCnt > (int)g_gd.mx) { g_gd.mx = hitCnt; }')
    return txt, {'hooks': ['grp', 'hit', 'run', 'mx', 'cells', 'nq']}


def build(pkg, work, patched, tag, base=False):
    sg.SG_PROBE_HEADER = ''
    if patched:
        sg.instrument_core = probe_base if base else probe_new
    else:
        sg.instrument_core = lambda core: (core, {'hooks': []})
    exe, _ = sg.compose(pkg, True, tag, work, probe=True)
    return exe


def _read(d, ep):
    for ln in (ep or '').splitlines():
        if ln.startswith('[GD] '):
            for tok in ln[5:].split():
                k, v = tok.split('=')
                d[k] = int(v)
    return d


def main():
    work = tempfile.mkdtemp(prefix='_v1840_')
    ab.CASE = os.path.join(work, '_case_gd.txt')
    cases = [sg.mk_case(*c) for c in CASES]
    exe_a = build(BASE, work, False, 'base')
    exe_b = build(NEW, work, False, 'new')
    exe_p = build(NEW, work, True, 'probe')
    exe_q = build(BASE, work, True, 'probebase', base=True)
    rows, cnt = [], []
    ok_all = True
    for name, c in zip([x[0] for x in CASES], cases):
        ra, ea = ab.run(exe_a, c, os.path.join(work, '_a.txt'), bn=BN)
        rb, eb = ab.run(exe_b, c, os.path.join(work, '_b.txt'), bn=BN)
        if ra is None or rb is None:
            rows.append((name, 'CRASH', ((ea or '') + (eb or ''))[-300:]))
            ok_all = False
            continue
        same = (ra == rb)
        ok_all = ok_all and same
        rows.append((name, 'SAME' if same else 'DIFF', '%d B' % len(ra)))
        dn = _read({}, ab.run(exe_p, c, os.path.join(work, '_p.txt'), bn=BN)[1])
        db = _read({}, ab.run(exe_q, c, os.path.join(work, '_q.txt'), bn=BN)[1])
        cnt.append((name, db, dn))

    out = ['# v1840-groupdc · bn=%d 逐字节对拍（对照 %s）+ DMA 描述符笔数' % (BN, BASE), '',
           '| 用例 | 结果 | 字节 |', '|---|---|---|']
    for n, s, e in rows:
        out.append('| %s | %s | %s |' % (n, s, e))
    out += ['', '**逐字节总判**：%s' % ('ALL SAME' if ok_all else 'HAS DIFF'), '',
            '计数是 **40 核总和 / 整次运行**（shim 计数器全局累加）。',
            '`grp` = 走「命中行整行写」组尾的次数、`hit` = ΣhitCnt（命中行数）、`run` = Σ连续段数、',
            '`one` = 只含 1 行的段数、`mx` = 最长段、`cells` = 走 cells 臂的格数、`Σnq` = 覆盖查询数。', '',
            '| 用例 | grp | hit(旧行数) | run(新段数) | 旧笔数=2·hit | 新笔数=2·run | 降幅 | one | mx | cells | Σnq |',
            '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    tot_b = tot_n = 0
    for n, db, dn in cnt:
        hb, rb_ = db.get('hit', -1), dn.get('run', -1)
        ob, on = 2 * hb, 2 * rb_
        tot_b += max(ob, 0)
        tot_n += max(on, 0)
        pct = (100.0 * (on - ob) / ob) if ob > 0 else 0.0
        out.append('| %s | %d | %d | %d | %d | %d | %+.1f%% | %d | %d | %d | %d |' % (
            n, dn.get('grp', -1), hb, rb_, ob, on, pct,
            dn.get('one', -1), dn.get('mx', -1), dn.get('cells', -1), dn.get('nq', -1)))
    out += ['', '合计（6 用例）：旧 **%d** 笔 → 新 **%d** 笔 = **%+.1f%%**' % (
        tot_b, tot_n, (100.0 * (tot_n - tot_b) / tot_b) if tot_b else 0.0)]
    io.open(os.path.join(ROOT, 'build', '_groupdc_verify.txt'), 'w',
            encoding='utf-8', newline='\n').write('\n'.join(out) + '\n')
    print('RESULT: %s' % ('ALL SAME' if ok_all else 'HAS DIFF'))
    for n, s, e in rows:
        print('  %-26s %s %s' % (n, s, e))
    for n, db, dn in cnt:
        print('  %-26s hit=%-6d run=%-6d mx=%-3d cells=%-3d nq=%d' % (
            n, db.get('hit', -1), dn.get('run', -1), dn.get('mx', -1),
            dn.get('cells', -1), dn.get('nq', -1)))


if __name__ == '__main__':
    main()
