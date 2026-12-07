# -*- coding: utf-8 -*-
"""`v1390-rowwide` 的**覆盖率插桩报告**（新建脚本，不是常设门禁；只写 `build/cb01/rowwide/`）。

## 为什么必须有这个脚本
AGENTS 纪律 ⑳ 第二例：`v1231-idrow` 七门全绿（含 `bn=40` 8/8），但那条"命中行向量写"在判题 c6 上
**一次都没跑**（`bs` 恒假）。本脚本回答四件事，全部**问内核**（探针打在真实执行位置）：

  ① **`bs`（攒批 / 行向量共用的那道门）真了几次** —— 用来证明"改步长这一行确实生效"。
  ② **`rowOK`（命中行向量写）真了几次、覆盖多少查询** —— 本包的预登记主判据。
  ③ **多少查询真进了 `if (m4 > 0)` 那段 8 槽向量主体** —— 光 `rowOK` 真不够（还要 `nhx >= 16`）。
  ④ **`Σnq == m`**（每核：各 chunk 的 `nq` 之和 == 该核 `qs1-qs0`；全局 == `m`）。

## 三个变体（同一套探针、同一套 fixture、同一个驱动）
  - `par` = 父包 `ops/radius/v1231-idrow`
  - `new` = `ops/radius/v1390-rowwide`（本包）
  - `rev` = 本包源码**把新加的夹逼那一行删掉**（严格意义的"改回 `+= QM`"反向对照，其余字节相同）
            ⇒ `rev` 的读数必须与 `par` 逐项相同，否则说明读数来自别的因素。

## 做法
`fprintf(stderr, "[RWCOV] …")` 探针只落在 `build/cb01/rowwide/_cov/` 的临时 TU 里；
**`ops/` 里的包一个字节都不动**。编译用与门禁**完全相同**的 shim + driver
（`build/research/2dtile/{shim2dt.h,drv.cpp}`，`-O2 -std=c++17 -w`）。

## 两趟
`bs` 的最后一条是 `(reinterpret_cast<uint64_t>(a.o0) & 31u) == 0`，本地驱动的 `o0` 来自
`std::vector<int64_t>`（只保证 16 B 对齐）⇒ `raw` 趟会把 `bs` 随机打成假（**仿真器假象**）。
判题机的 `out` 是 `aclrtMalloc` 出来的、恒 512 B 对齐 ⇒ **`aln` 趟（o0 强推 32 B 对齐）才是判题机代用**，
本报告一律取 `aln` 趟。

## 受控点云（不是 `case_of` 的随机云）
`clustered()`：点按 512 点一组排布，组内每 `j` 个点挤成一簇（簇内偏移 ≤ 0.03，`r = 1.0` ⇒ 全中），
簇心间距 8·`r`（⇒ 绝不跨簇命中）。查询钉在簇心 ⇒ **每（查询, 块）命中数恰为 `j`**（`nh = j`）。
`j` 扫 `{4, 8, 15, 16, 17, 32}`：`nhx = min(j, 16)` ⇒ `j <= 15` 走 `nhx < 16` 的标量支、`j >= 16` 才进 m4 主体。

## 用法
    python -B build\\cb01\\rowwide\\cov.py
退出码 0 = 报告生成成功（覆盖度报告，不判 PASS/FAIL）。
"""
import importlib.util
import io
import os
import subprocess
import sys

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
REF = ab.REF

OUTD = os.path.join(HERE, '_cov')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

PKG_PAR = os.path.join(ROOT, 'ops', 'radius', 'v1231-idrow', 'op_kernel', 'radius.cpp')
PKG_NEW = os.path.join(ROOT, 'ops', 'radius', 'v1390-rowwide', 'op_kernel', 'radius.cpp')

PFX = '[RWCOV]'
LOG = []

MACROS = r'''
static inline void HRP(const char *tag, long v) {
    std::fprintf(stderr, "[RWCOV] arm %s v=%ld\n", tag, v);
}
'''


def log(s=''):
    print(s)
    LOG.append(s)


# ================================================================ 探针
PC_DEFS = (
    '#define PC_FMT_CHUNK "[RWCOV] chunk qs0=%d qs1=%d qb=%d nq=%ld nslot=%ld bs=%d burst=%d'
    ' seg=%d ign=%d sg=%d k=%ld ntab=%u wok=%d aln=%d rok=%d nb=%ld\\n"\n'
    '#define PC_FMT_M4    "[RWCOV] m4 qs0=%d qs1=%d qi=%d m4=%ld nhx=%ld cntq=%ld nb=%ld\\n"\n'
)

# ① chunk 级：钉在 `rowOK` 声明那一行**末尾**（rowOK 已在作用域内）。所有字段都是 chunk 级量
#    （同一个 chunk 的每个 nbase 块都打一次、值相同）⇒ Python 侧按 (qs0,qs1,qb,nq) 去重。
A_ROWOK = '&& (a.k > 0) && (a.k <= 256) && (a.k % 4 == 0) && (ntab >= 8u);'
P_ROWOK = (A_ROWOK + '\n'
           '            { std::fprintf(stderr, PC_FMT_CHUNK, (int)qs0, (int)qs1, (int)qbase,'
           ' (long)nq, (long)nslot, (int)bs, (int)sk.burst, (int)a.seg, (int)a.ignSame, (int)segGate,'
           ' (long)a.k, (unsigned)ntab, (int)wOK,'
           ' (int)(reinterpret_cast<uint64_t>(a.o0) & 31u), (int)rowOK, (long)NB); }')

# ② m4 主体：只在该 `if (m4 > 0)` 体**真的执行**时触发（探针插在开括号之后）。
A_M4 = 'if (m4 > 0) {'
P_M4 = (A_M4 + '\n'
        '                                        { std::fprintf(stderr, PC_FMT_M4, (int)qs0, (int)qs1,'
        ' (int)(qbase + q), (long)m4, (long)nhx, (long)cntq, (long)nbase); }')

# ③ 进臂：三处 `RadiusGridScan` / cells 臂调用前各打一发，确认本 fixture 真进了 `RadiusGridScan`。
ARMS = [
    ('cellstry',
     '    if (a.bx == 1 && a.by == 1 && armWorth &&\n'
     '        RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'),
    ('grid32',
     '            if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'),
    ('grid16',
     '            if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'),
]


def instrument(core):
    for name, anchor, repl in (('rowOK', A_ROWOK, P_ROWOK), ('m4', A_M4, P_M4)):
        n = core.count(anchor)
        if n != 1:
            raise SystemExit('探针锚点 `%s` 命中 %d 次（应为 1）：内核结构与预期不符，拒绝出报告。'
                             % (name, n))
        core = core.replace(anchor, repl)
    for name, anchor in ARMS:
        n = core.count(anchor)
        if n != 1:
            raise SystemExit('进臂锚点 `%s` 命中 %d 次（应为 1）。' % (name, n))
        tag = name
        core = core.replace(anchor, '    { HRP("%s", 0); }\n%s' % (tag, anchor))
    return core


DRV_PAD_OLD = ('    const int64_t PAD = 64;\n'
               '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);')
DRV_PAD_NEW = ('    int64_t PAD = 64;\n'
               '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 8), 424242);\n'
               '    while ((((unsigned long long)(std::uintptr_t)(big.data() + PAD)) & 31u) != 0u)'
               ' { ++PAD; }')

REV_ANCHOR = '        if ((wq > 0) && (wq < qstep)) { qstep = wq; }'


def compose(which, align=True):
    path = PKG_NEW if which in ('new', 'rev') else PKG_PAR
    with io.open(path, encoding='utf-8') as f:
        full = f.read()
    if which == 'rev':
        if full.count(REV_ANCHOR) != 1:
            raise SystemExit('反向对照锚点不唯一（内核结构与预期不符）。')
        full = full.replace(REV_ANCHOR, '        (void)wq;   // [rev] 反向对照：夹逼删掉 ⇒ qstep 恒 QM')
    tmp = os.path.join(OUTD, '_src_%s.cpp' % which)
    with io.open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(full)
    core = instrument(ab.SIM.extract_core(tmp))
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    if align:
        if drv.count(DRV_PAD_OLD) != 1:
            raise SystemExit('驱动的 PAD 那两行变了，B 趟的对齐补丁对不上：请核对 drv.cpp。')
        drv = drv.replace(DRV_PAD_OLD, DRV_PAD_NEW)
    parts = [
        '// 自动生成，勿手改（build/cb01/rowwide/cov.py）  %s  探针版  %s'
        % (which, 'aln 趟（o0 强推 32 B 对齐 = 判题机代用）' if align else 'raw 趟'),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim, 'using namespace AscendC;', PC_DEFS, MACROS,
        '#define RADIUS_HAVE_VEC 1',
        core, drv,
    ]
    tag = 'aln' if align else 'raw'
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (which, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (which, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('探针版编译失败（%s / %s 趟）' % (which, tag))
    return exe


# ================================================================ 受控点云
FAR = 2000.0
BLK = 512


def clustered(n, m, d, j):
    """受控点云：每（查询, 块）命中数恰为 `j`。点按 512 分组，组内每 j 个点一簇，簇心间距 8。"""
    gx = np.full((n, d), np.float32(FAR), dtype=np.float32)
    per_grp = BLK // j
    if per_grp < 1:
        raise SystemExit('j=%d 大于组内块长 %d' % (j, BLK))
    centers = []
    for b in range(n // BLK):
        base = b * BLK
        for c in range(per_grp):
            gid = b * per_grp + c
            cx = 8.0 * (gid % 32)
            cy = 8.0 * ((gid // 32) % 32)
            centers.append((cx, cy))
            for e in range(j):
                # 簇内 **零偏移**：坐标恰为簇心 ⇒ fp16 也逐位可表示（`dump_case` 拒绝有损 f16）。
                # 重合点是合法输入（题面不禁止重复点），且 `d2 = 0 <= r2` ⇒ 必中。
                gx[base + c * j + e, 0] = np.float32(cx)
                gx[base + c * j + e, 1] = np.float32(cy)
    if not centers:
        raise SystemExit('没有簇（n=%d 太小）' % n)
    gy = np.zeros((m, d), dtype=np.float32)
    for q in range(m):
        cx, cy = centers[q % len(centers)]
        gy[q, 0] = np.float32(cx)
        gy[q, 1] = np.float32(cy)
    return gx, gy


def mkcase(n, m, d, k, j, dt='f32', r=1.0):
    gx, gy = clustered(n, m, d, j)
    return REF._mk_case(gx, gy, r, k, [0, n], [0, m], ignore_same=False, dtype=dt)


# ================================================================ 跑 + 解析
def parse(err):
    ch, m4, arms = [], [], []
    for ln in (err or '').split('\n'):
        ln = ln.strip()
        if not ln.startswith(PFX):
            continue
        body = ln[len(PFX):].strip()
        head = body.split(' ', 1)[0]
        if head == 'arm':
            arms.append(body.split()[1])
            continue
        kv = {}
        for it in body.split():
            if '=' in it:
                a, b = it.split('=', 1)
                kv[a] = int(b)
        (ch if head == 'chunk' else m4).append(kv)
    return dict(chunk=ch, m4=m4, arms=arms)


def run(exe, case, tag, bn=40):
    out = os.path.join(OUTD, '%s.bn%d.txt' % (tag, bn))
    raw, err = ab.run(exe, case, out, bn)
    if PFX not in (err or ''):
        raise SystemExit('驱动崩溃 / 无探针输出（%s）：%s' % (tag, (err or '')[:400]))
    return parse(err)


def dedup(ch):
    """同一 chunk 会被每个 nbase 块各打一次 ⇒ 按 (qs0,qs1,qb,nq) 去重。"""
    seen, out = set(), []
    for x in ch:
        key = (x['qs0'], x['qs1'], x['qb'], x['nq'])
        if key in seen:
            continue
        seen.add(key)
        out.append(x)
    return out


def table(d, m):
    ch = dedup(d['chunk'])
    bs = [x for x in ch if x['bs']]
    rok = [x for x in ch if x['rok']]
    m4q = sorted({(x['qs0'], x['qi']) for x in d['m4'] if x['m4'] > 0})
    per = {}
    for x in ch:
        per[(x['qs0'], x['qs1'])] = per.get((x['qs0'], x['qs1']), 0) + x['nq']
    badcore = [k for k, v in per.items() if v != k[1] - k[0]]
    return dict(nchunk=len(ch), bs=len(bs), bscov=sum(x['nq'] for x in bs), rok=len(rok),
                cov=sum(x['nq'] for x in rok), m4=len(m4q),
                bssg=sum(1 for x in ch if x['bs'] and x['sg']),
                ncore=len(per), qsum=sum(x['nq'] for x in ch), badcore=badcore, per=per,
                k=ch[0]['k'] if ch else -1, nb=ch[0]['nb'] if ch else -1,
                sg=ch[0]['sg'] if ch else -1, arms=d['arms'], chunk=ch)


# ================================================================ 用例
SPECS = [
    dict(lbl='c6', n=4096, m=10400, d=2, k=16, dt='f32',
         why='fp32 / D2 / 单批 / k=16<64 / n=4096<8192 ⇒ NB=512 档；m=10400 ⇒ 40 核每核 260 条'),
    dict(lbl='c6-256', n=4096, m=10240, d=2, k=16, dt='f32',
         why='同上但 m=10240 ⇒ 每核恰 256 条 = **边界内侧**（256*16 == WSLOT，segGate 为假）'),
    dict(lbl='c6-257', n=4096, m=10280, d=2, k=16, dt='f32',
         why='**边界外侧**：每核恰 257 条（257*16 = 4112 > WSLOT ⇒ 父包 bs 假、segGate 真）'),
    dict(lbl='c3', n=4097, m=1240, d=2, k=64, dt='f16',
         why='fp16 / D2 / 单批 / k=64 ≥ 64；m=1240 ⇒ 40 核每核 31 条'),
]
DENS = [4, 8, 15, 16, 17, 32]
BYLBL = {s['lbl']: s for s in SPECS}


def main():
    log('== 覆盖率插桩：v1390-rowwide（本包） vs v1231-idrow（父包） ==')
    for w, p in (('par', PKG_PAR), ('new', PKG_NEW)):
        log('   %-4s %-52s %d B' % (w, os.path.relpath(p, ROOT), os.path.getsize(p)))
    exe = {}
    for w in ('new', 'rev', 'par'):
        exe[w] = compose(w, True)
        log('   探针版编译 OK：%s（aln 趟）' % w)

    cases = {}
    for s in SPECS:
        for j in DENS:
            cases[(s['lbl'], j)] = mkcase(s['n'], s['m'], s['d'], s['k'], j, s['dt'])
        log('   fixture 造好 %-7s n=%-5d m=%-6d d=%d k=%-3d %s' %
            (s['lbl'], s['n'], s['m'], s['d'], s['k'], s['dt']))

    for s in SPECS:
        lbl, m = s['lbl'], s['m']
        log('')
        log('== ① `%s` 形状（%s）：覆盖率 / 进 m4 主体 ==' % (lbl, s['why']))
        log('   %-9s %6s %6s %10s %6s %10s %8s %7s %7s %s'
            % ('fixture', 'chunk', 'bs真', 'bs覆盖查询', 'rowOK', '覆盖查询', '总查询', '覆盖率',
               'm4查询', 'Σnq==m'))
        for j in DENS:
            for w in ('par', 'new'):
                t = table(run(exe[w], cases[(lbl, j)], '%s-j%d.%s' % (lbl, j, w)), m)
                log('   j=%-2d %-4s %6d %6d %10d %6d %10d %8d %6.1f%% %7d %s'
                    % (j, w, t['nchunk'], t['bs'], t['bscov'], t['rok'], t['cov'], m,
                       100.0 * t['cov'] / m, t['m4'],
                       'OK' if (t['qsum'] == m and not t['badcore']) else
                       '❌ qsum=%d/%d bad=%s' % (t['qsum'], m, t['badcore'])))
            log('   ' + '-' * 92)
        # **决定性一行**：`bs` 与 `segGate` 同真的 chunk 数。父包里应恒为 0（两者互补）；
        # 本包把 `bs` 推进了 `segGate` 为真的区域 ⇒ 同真数变满，而 `rowOK` 仍为 0。
        for w in ('par', 'new'):
            t = table(run(exe[w], cases[(lbl, 16)], '%s-j16.bssg.%s' % (lbl, w)), m)
            log('   【%s】`bs ∧ segGate` 同真 chunk = %d / 总 chunk %d'
                % (w, t['bssg'], t['nchunk']))

    log('')
    log('== ② 每核细表（`c6` / j=16 / bn=40）：chunk 划分逐核 + Σnq == 每核条数 ==')
    for w in ('par', 'new'):
        d = run(exe[w], cases[('c6', 16)], 'c6-j16.detail.%s' % w)
        t = table(d, BYLBL['c6']['m'])
        log('   %-4s 活动核 %d/40，chunk 总数 %d，Σnq=%d（m=%d），每核 Σnq 全等 = %s'
            % (w, t['ncore'], t['nchunk'], t['qsum'], BYLBL['c6']['m'],
               'YES' if not t['badcore'] else 'NO %s' % t['badcore']))
        ch = dedup(d['chunk'])
        items = []
        for (a, b) in sorted(t['per']):
            seq = [str(x['nq']) for x in ch if (x['qs0'], x['qs1']) == (a, b)]
            items.append('%d..%d:%s' % (a, b, '+'.join(seq)))
        log('   %-4s 每核 nq 序列（前 10 核）：%s'
            % (w, ', '.join(items[:10]) + ('' if len(items) <= 10 else ' …')))

    log('')
    log('== ③ 反向对照：`rev`（本包删掉夹逼那一行）/ `par`（父包）/ `new`（本包）==')
    log('   %-12s %-4s %6s %6s %10s %6s %10s %7s'
        % ('fixture', '变体', 'chunk', 'bs真', 'bs覆盖查询', 'rowOK', '覆盖查询', 'm4查询'))
    for lbl in ('c6', 'c6-256', 'c6-257', 'c3'):
        for w in ('par', 'rev', 'new'):
            t = table(run(exe[w], cases[(lbl, 16)], '%s-j16.%s' % (lbl, w)), BYLBL[lbl]['m'])
            log('   %-12s %-4s %6d %6d %10d %6d %10d %7d'
                % ('%s/j=16' % lbl, w, t['nchunk'], t['bs'], t['bscov'], t['rok'], t['cov'],
                   t['m4']))

    log('')
    log('== ④ c3 回归：chunk 数与 nq 序列是否与父包逐项相同 ==')
    for j in (16, 32):
        seq = {}
        for w in ('par', 'new'):
            d = run(exe[w], cases[('c3', j)], 'c3-j%d.%s' % (j, w))
            seq[w] = [(x['qs0'], x['qs1'], x['qb'], x['nq'])
                      for x in sorted(dedup(d['chunk']), key=lambda x: (x['qs0'], x['qb']))]
        log('   j=%-2d chunk 数 par=%d new=%d；nq 序列逐项相同 = %s'
            % (j, len(seq['par']), len(seq['new']), 'YES' if seq['par'] == seq['new'] else 'NO'))
        if seq['par'] != seq['new']:
            log('     par 前 6：%s' % seq['par'][:6])
            log('     new 前 6：%s' % seq['new'][:6])

    with io.open(os.path.join(HERE, 'COV_REPORT.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    log('')
    log('报告已落盘：build/cb01/rowwide/COV_REPORT.txt')
    return 0


if __name__ == '__main__':
    sys.exit(main())
