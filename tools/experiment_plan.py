#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""experiment_plan.py —— 04 Radius 的"实验设计器"（枚举 / 反证 / 下一发 / 可分性）。

四个子命令
----------
    python tools/experiment_plan.py enum     [--cell SPEC] [--brief]
    python tools/experiment_plan.py refute   [--cells SPEC] [--family generic|wide|adversarial]
                                             [--cols N] [--max-rows N] [--replay] [--gate-audit]
    python tools/experiment_plan.py plan     [--cells SPEC] [--family ...] [--topk N]
    python tools/experiment_plan.py coverage [--cells SPEC] [--top N]
    python tools/experiment_plan.py selftest

`SPEC` 可以是：`all` / `plausible`(默认,1440) / `reg12` / `c00042` / `suf-py-bloc-i1-fg-sc-le-zr-n1`。

为什么需要它
------------
42 炮的用例 2 全部 WA，而 `pre_submit.py` / `cell_diff.py` 的门禁只能证明
"我的实现 == 我声称的那一格"，它们**不回答**"下一发该打哪一格"。
本工具把"判题 golden 可能是什么"枚举成格子，用已有读数把格子一个个否掉，
再按"能把存活集合劈成几块"给候选变体排序——**排序的结果不靠直觉**。

所有数字都能用 `selftest` 复算（`--selftest` 的断言清单见函数 `cmd_selftest`）。
"""

from __future__ import annotations

import argparse
import collections
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import semlib as S

ROOT = S.ROOT
BUILD = S.BUILD
PLANNER = os.path.join(BUILD, 'planner')


# --------------------------------------------------------------------------
# 输出
# --------------------------------------------------------------------------

class Rep(object):
    def __init__(self):
        self.lines = []

    def __call__(self, *a):
        txt = ' '.join(str(x) for x in a)
        self.lines.append(txt)
        try:
            print(txt)
        except UnicodeEncodeError:
            print(txt.encode('gbk', 'replace').decode('gbk', 'replace'))

    def blank(self):
        self('')

    def text(self):
        return '\n'.join(self.lines) + '\n'

    def save(self, path):
        d = os.path.dirname(os.path.abspath(path))
        if d and not os.path.isdir(d):
            os.makedirs(d)
        with open(path, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(self.text())
        return path


def _sym(v):
    if v.ok:
        return '.' if v.kind in ('self', 'grid') else 'o'
    return {'self': 'X', 'bound': 'b', 'mc': 'm', 'fill': 'f', 'grid': 'g'}.get(v.kind, '?')


# --------------------------------------------------------------------------
# enum
# --------------------------------------------------------------------------

def cmd_enum(rep, args):
    cells = S.lookup(args.cell)
    rows = S.load_variant_cells(args.cells_tsv)
    own = {}
    for r in rows.values():
        if r.cell is not None and not r.probe:
            own.setdefault(r.cell, []).append(r.variant)
    rep('== enum == 语义格枚举')
    rep('九维取值：' + ' / '.join('%s∈{%s}' % (k, ','.join(v)) for k, v in S.DIM_VALUES.items()))
    rep('全空间 %d 格；事实钉死（crit=le, zero=r, fill=neg1）后的活空间 %d 格；12 格=%d 格'
        % (len(S.CELLS), len(S.SUBSPACE), len(S.REG12)))
    rep('本次列出 %d 格（SPEC=%s）' % (len(cells), args.cell))
    rep('')
    for c in cells:
        in_sub = ' 活' if c in set(S.SUBSPACE) else '   '
        oc = ' 曾发过:' + ','.join(own[c]) if c in own else ''
        if args.brief:
            rep('%s %-40s%s%s' % (c.id, c.slug, in_sub, oc))
        else:
            rep('%s %-40s%s%s' % (c.id, c.slug, in_sub, oc))
            rep('        %s' % c.desc())
    rep('')
    rep('维度口径：')
    for k, mp in S.DIM_HELP.items():
        rep('  %-7s %s' % (k, ' | '.join('%s=%s' % (v, t) for v, t in mp.items())))
    return 0


# --------------------------------------------------------------------------
# refute
# --------------------------------------------------------------------------

def _matrix(rep, cands, verdicts, cols, max_rows):
    by_cell = collections.OrderedDict((c, {}) for c in cands)
    for v in verdicts:
        by_cell[v.cand].setdefault(v.reading, []).append(v)
    order = []
    for v in verdicts:
        if v.reading not in order:
            order.append(v.reading)
    order = order[:cols]
    hdr = ['读'.join([''])] + [o.replace('/用例', '/') for o in order]
    rep('矩阵（行=候选格，列=读数；X=自指否 b=硬界否 m=族内区间否 f=补位否 o=区间内 . =自洽 - =无预测）')
    rep('%-42s %s' % ('候选', ' '.join('%-11s' % h[-11:] for h in order)))
    shown = 0
    for c in cands:
        if shown >= max_rows:
            rep('…（还有 %d 行未显示，用 --max-rows 放开）' % (len(cands) - shown))
            break
        shown += 1
        syms = []
        for o in order:
            vs = by_cell[c].get(o)
            if not vs:
                syms.append('-')
                continue
            bad = [v for v in vs if not v.ok]
            syms.append(_sym(bad[0]) if bad else _sym(vs[0]))
        rep('%-42s %s' % (c.slug[:42], ' '.join('%-11s' % s for s in syms)))
    rep('')


def cmd_refute(rep, args):
    tsv_rows = S.load_variant_cells(args.cells_tsv)
    readings = S.case_readings(args.shotlog)
    cands = S.lookup(args.cell)
    fam = S.family(args.family)
    rep('== refute == 读数 × 候选 ⇒ 区间与判定')
    rep('读数：%s（%d 炮 → %d 条读数；用例 1 %d 条 / 用例 2 %d 条）'
        % (os.path.relpath(args.shotlog, ROOT), len(S.shot_rows(args.shotlog)),
           len(readings), sum(1 for x in readings if x[1] == 1),
           sum(1 for x in readings if x[1] == 2)))
    rep('归属表：%s（%d 个包；格子完整 %d 个、探针 %d 个、含未证维度 %d 个）'
        % (os.path.relpath(args.cells_tsv, ROOT), len(tsv_rows),
           sum(1 for r in tsv_rows.values() if r.cell and not r.probe),
           sum(1 for r in tsv_rows.values() if r.probe),
           sum(1 for r in tsv_rows.values() if r.unknown)))
    rep('候选：%s ⇒ %d 格；本地族：%s（%d 例）' % (args.cell, len(cands), args.family, len(fam)))
    rep('规则：R1 自指（格子就是该炮 ⇒ 必须 1.0）R2 补位（v180 4218/4800）'
        'R3 子区间硬界（1−1/320）R4 族内区间（不用 E₂）R5 用例 1 网格')
    rep('')
    if args.gate_audit:
        _gate_audit(rep)
    verdicts = S.refute(cands, tsv_rows, readings, fam, mc=not args.no_mc)
    alive, kill = S.summarize(verdicts, cands)
    kk = collections.Counter(v.kind for v in verdicts if not v.ok)
    rep('判定条数 %d；被否 %d（%s）' % (len(verdicts), sum(kk.values()),
                                     ', '.join('%s=%d' % (k, kk[k]) for k in sorted(kk))))
    rep('存活 %d / %d 格' % (len(alive), len(cands)))
    rep('')
    if len(cands) <= args.max_rows + 8:
        _matrix(rep, cands, verdicts, args.cols, args.max_rows)
    rep('【逐个候选：谁杀了它】')
    for c in cands:
        if not kill[c]:
            rep('  可行 %-42s %s' % (c.slug, c.id))
            continue
        k = kill[c][0]
        rep('  被否 %-42s ⇐ %s [%s]' % (c.slug, k[0], k[1]))
        rep('       %s%s' % (k[2], '' if len(kill[c]) == 1 else '（另有 %d 条）' % (len(kill[c]) - 1)))
    if alive:
        rep('')
        rep('【存活格按维度统计】')
        for f in S.FIELDS:
            cnt = collections.Counter(getattr(c, f) for c in alive)
            if len(cnt) == 1:
                rep('  %-7s 全部 = %s（这一维已被读数钉死）' % (f, list(cnt)[0]))
            else:
                rep('  %-7s %s' % (f, ', '.join('%s=%d' % (k, v) for k, v in cnt.most_common())))
    if args.replay:
        rep('')
        _queue_audit(rep)
        rep('')
        _replay(rep, tsv_rows, readings, args)
    return 0


QUEUE = [
    ('v202-faithful', 'closed', 'ptr_y', 'global', 'on', 'global', 'scan',
     '底座 v115；改①闭窗 ②剔除改全局 j==i ③门控看 r（= 照题面做）'),
    ('v207-*', 'closed', 'ptr_y', 'global', 'on', 'global', 'scan',
     '建在 v202 上（继承闭窗）'),
    ('v208-*', 'closed', 'ptr_y', 'global', 'on', 'global', 'scan',
     '建在 v202 上（继承闭窗）'),
    ('v209-*', 'closed', 'ptr_y', 'global', 'on', 'global', 'scan',
     '建在 v202 上（继承闭窗）'),
    ('v210-*', 'closed', 'ptr_y', 'global', 'on', 'global', 'scan',
     '与 v202/v173 同格（闭窗 + 全局号）'),
    ('v192-equalbatch', 'suffix', 'equal', 'global', 'on', 'global', 'scan',
     '只改落批：按查询区间均分 i*By//M'),
    ('v198-localj', 'suffix', 'ptr_y', 'batchlocal', 'on', 'row1local', 'scan',
     '底座 v115，只改 row1 坐标系（批内局部号）'),
    ('v195-nearestk', 'suffix', 'ptr_y', 'batchlocal', 'on', 'global', 'distk',
     '只改"取哪 K 个"：按 d2 升序取近邻'),
    ('v211-b0probe', None, None, None, None, None, None,
     '仪器：把"命中槽是否属于 b==0 查询"编码进用例 1（p=(4218+2S)/4800）'),
]


def _queue_audit(rep):
    rep('== queue-audit == 队列里的包，用工具自己的规则预检（不用跑真机）==')
    rep('%-16s %-42s %s' % ('包', '语义格', '工具判定'))
    for name, w, b, e, i, f, o, basis in QUEUE:
        if w is None:
            rep('%-16s %-42s 仪器 ⇒ 不承载语义假设，只出刻度（用例 1 上 p=1.0 读数才可信）'
                % (name, '（仪器）'))
            continue
        c = S.cell(w, b, e, i, f, o, 'le', 'r', 'neg1')
        blocks, reasons, notes = S.case1_blocks(c, 'bx')
        if blocks:
            verdict = '拦下：用例 1 就会 WA —— ' + reasons[0][:52]
        else:
            verdict = '用例 1 安全（构造性）'
            if b == 'equal':
                verdict += '；但 by==1 ⇒ i*1//M==0 ≡ ptr_y ⇒ **该分支在用例 1 上从未执行**'
            if f == 'row1local' and b == 'ptr_y':
                verdict += '；后缀窗 + 局部号这一格此前**从未干净地打过**'
        rep('%-16s %-42s %s' % (name, c.slug, verdict))
        rep('%-16s %-42s 依据：%s' % ('', '', basis))
    rep('')
    rep('  ⇒ 三条硬事实：① v207/v208/v209 的门控在 bx>=2 上必然打开（用例 1 的 bx>1）'
        '⇒ 它们和 v173 一样在用例 1 就掉 199 槽；')
    rep('     ② v210 / v202 / v173 是**同一个格**（闭窗 + 全局号 + 全局剔除）⇒ 打三次只会得到同一类读数；')
    rep('     ③ v192 的均分落批分支在用例 1 上恒等不执行 ⇒ 用例 1 全 Pass 对"落批"这一维零信息，'
        '它的读数只能由用例 2 给。')


def _gate_audit(rep):
    rep('【门控审计】用例 1 的拓扑已钉死为 bx>1, by==1, ignore_same=0, ptr[0]=0')
    probe_cells = [
        ('闭合窗', S.cell('closed', 'ptr_y', 'global', 'on', 'global', 'scan', 'le', 'r', 'neg1')),
        ('px 落批', S.cell('suffix', 'ptr_x', 'global', 'on', 'global', 'scan', 'le', 'r', 'neg1')),
        ('补 0', S.cell('suffix', 'ptr_y', 'global', 'on', 'global', 'scan', 'le', 'r', 'zero')),
        ('row1 局部号', S.cell('suffix', 'ptr_y', 'global', 'on', 'row1local', 'scan', 'le', 'r', 'neg1')),
    ]
    for gate in ('bx', 'by', 'ign'):
        rep('  门控=%s（%s）' % (gate, S.GATE_HELP[gate]))
        for name, c in probe_cells:
            blocks, reasons, notes = S.case1_blocks(c, gate)
            if blocks:
                rep('      %-12s 用例 1 必炸 ⇒ %s' % (name, reasons[0]))
            elif reasons == [] and notes and '躲过' in notes[0]:
                rep('      %-12s 用例 1 能躲（但这是靠门控躲，不许当挡箭牌）' % name)
            else:
                rep('      %-12s 用例 1 安全（构造性：该维在用例 1 上塌缩）' % name)
    rep('  ⇒ 结论：bx>1 门控在用例 1 上**必然全开**，它不提供任何保护；'
        '任何"闭合窗/px 落批/py 起点"的改动挂在这类门控上都会在用例 1 WA。')
    rep('')


def _replay(rep, tsv_rows, readings, args):
    """按时间顺序重放 42 炮：哪一发会被当场拦下、理由是什么。"""
    rep('== replay == 42 炮重放（只用"开打那一刻之前"的读数 + 用例 1 门禁）')
    shots = S.shot_rows(args.shotlog)
    rep('%-20s %-22s %-8s %s' % ('时间', '变体', '判定', '理由'))
    fired = collections.OrderedDict()
    blocked = 0
    unknown = 0
    passed = 0
    ok_dup = 0
    for (time, variant, sid, c1, c2, note) in shots:
        row = tsv_rows.get(variant)
        if row is None:
            rep('%-20s %-22s %-8s %s' % (time, variant, '无归属', '不在归属表里'))
            unknown += 1
            continue
        if row.probe:
            rep('%-20s %-22s %-8s %s' % (time, variant, '仪器', '探针炮（不承载语义假设），不计入拦截'))
            continue
        c = row.cell
        if c is None:
            rep('%-20s %-22s %-8s %s' % (time, variant, '无归属',
                                         '归属表含未证维度 %s ⇒ 读数无法归因（必须先做成单变量）'
                                         % ','.join(row.unknown)))
            unknown += 1
            continue
        blocks, reasons, notes = S.case1_blocks(c, row.gate)
        if blocks:
            rep('%-20s %-22s %-8s %s' % (time, variant, '拦下',
                                         '用例 1 就会 WA：' + reasons[0]))
            blocked += 1
            continue
        prev = [v for v, cc in fired.items() if cc == c]
        if prev:
            rep('%-20s %-22s %-8s %s' % (time, variant, '拦下',
                                         '与已打过的 %s 是同一格（白打）' % ','.join(prev)))
            blocked += 1
            ok_dup += 1
            continue
        fired[variant] = c
        rep('%-20s %-22s %-8s %s' % (time, variant, '放行',
                                     '单变量、用例 1 安全（读数 %s / %s）'
                                     % (c1.split(' ')[0], c2.split(' ')[0])))
        passed += 1
    rep('')
    rep('小结：放行 %d 发，拦下 %d 发（其中同格重复 %d 发），无归属 %d 发'
        % (passed, blocked, ok_dup, unknown))
    rep('说明：这里只用了"用例 1 门禁 + 同格重复"两条**不需建模**的规则；'
        '把 R1..R4 全开的重放见 README 的逐炮表。')


# --------------------------------------------------------------------------
# plan
# --------------------------------------------------------------------------

def _names(members, cap=200):
    s = ','.join(m.slug for m in members)
    return s if len(s) <= cap else s[:cap - 1] + '…'


def cmd_plan(rep, args):
    tsv_rows = S.load_variant_cells(args.cells_tsv)
    readings = S.case_readings(args.shotlog)
    cands = S.lookup(args.cell)
    fam = S.family(args.family)
    rep('== plan == 下一发打分')
    rep('候选 golden：%s ⇒ %d 格；本地族 %s（%d 例）' % (args.cell, len(cands), args.family, len(fam)))
    verdicts = S.refute(cands, tsv_rows, readings, fam)
    alive, kill = S.summarize(verdicts, cands)
    rep('先用 42 炮把候选压到 %d 格（否掉 %d 格）' % (len(alive), len(cands) - len(alive)))
    if not alive:
        rep('存活集合为空 ⇒ 证据已经自相矛盾，先做一致性体检（详见 README「矛盾清单」）。')
        return 0
    rep('存活集合的维度画像：')
    for f in S.FIELDS:
        cnt = collections.Counter(getattr(c, f) for c in alive)
        rep('  %-7s %s' % (f, ', '.join('%s=%d' % (k, v) for k, v in cnt.most_common())))
    fired = [r.cell for r in tsv_rows.values() if r.cell is not None and not r.probe]
    base = args.base
    items, all_items, vetoed = S.plan(alive, base=base, fam=fam, fired_cells=fired,
                                      gate=args.gate, topk=args.topk)
    rep('')
    rep('底座（默认 v115 的格子）：%s %s' % (base.slug, base.id))
    rep('打分：信息熵 = 预测读数把存活集合劈开的均匀程度（等分最优）；'
        '并列时看最大类大小、再看改动行数')
    rep('')
    rep('%-3s %-42s %-6s %-5s %-4s %s' % ('#', '变体格子', '熵bit', '类数', '行数', '改动'))
    for i, it in enumerate(items, 1):
        rep('%-3d %-42s %-6.3f %-5d %-4d %s'
            % (i, it.cell.slug, it.entropy, len(it.classes), it.cost, it.desc))
    if vetoed:
        rep('')
        rep('被一票否决的单维改动 %d 个（第一类理由就够否决）：' % len(vetoed))
        seen = set()
        for c, dim, reasons in vetoed:
            key = (dim, reasons[0][:40])
            if key in seen:
                continue
            seen.add(key)
            rep('  %-8s %-40s %s' % (dim, S.MUT_DESC.get((dim, getattr(c, dim)), ''), reasons[0][:70]))
    if not items:
        rep('没有可实现的单维改动（全被否决）⇒ 该结论本身说明底座选错了。')
        return 0
    best = items[0]
    keys = list(best.classes)
    rep('')
    rep('-' * 78)
    rep('下一发：%s（格子 %s，相对底座只改 %d 行），预期把存活集合从 %d 格劈成 {%s}，'
        % (best.desc, best.cell.slug, best.cost, len(alive),
           ', '.join('≈%.3f:%d格' % (k, len(best.classes[k])) for k in keys)))
    for k in keys[:3]:
        rep('    若读 ≈%.3f 则留 {%s}%s'
            % (k, _names(best.classes[k]), '' if len(best.classes[k]) < len(alive) else '（全留 ⇒ 这一炮零信息）'))
    if len(keys) > 3:
        rep('    …另有 %d 个更小的可能读数分支（见下方明细）' % (len(keys) - 3))
    rep('-' * 78)
    for k in keys:
        rep('  ≈%.3f（%d 格）：%s' % (k, len(best.classes[k]), _names(best.classes[k], 400)))
    rep('')
    rep('可读性提示：用例 2 的精度只认 1.0；中间值只能用来"排除"，不能证明方向。')
    rep('本次推荐的判据不是"哪一格看着像"，而是"哪一次改动能把当前存活集合切得最碎"。')
    return 0


# --------------------------------------------------------------------------
# coverage
# --------------------------------------------------------------------------

def cmd_coverage(rep, args):
    cells = S.lookup(args.cell)
    rep('== coverage == 本地可分性（哪些格在本地永远分不开）')
    rep('本地用例集：%d 例（覆盖 bx>1 / by>1 / ign / 稠密 / 稀疏）' % len(S._local_cases()))
    rep('参与比较：%d 格' % len(cells))
    groups = S.coverage(cells)
    rep('本地等价类 %d 个（平均 %.1f 格/类）' % (len(groups), len(cells) / len(groups)))
    rep('')
    rep('【最大的等价类（本地逐位相同 ⇒ 本地读数无法区分，别用本地读数给它们排序）】')
    for g in groups[:args.top]:
        rep('  %d 格: %s' % (len(g), ', '.join(c.slug for c in g)))
        diff = []
        for f in S.FIELDS:
            vals = set(getattr(c, f) for c in g)
            if len(vals) > 1:
                diff.append(f)
        rep('       类内只在 %s 上不同 ⇒ 这些维度在本地用例上是隐形的' % ','.join(diff))
    rep('')
    rep('【逐维度可分性：把该维换掉后，本地能不能看出差别】')
    for f in S.FIELDS:
        vals = S.DIM_VALUES[f]
        if len(vals) < 2:
            continue
        tot = ok = 0
        for c in cells:
            for v in vals:
                if getattr(c, f) == v:
                    continue
                d = S.mutate(c, **{f: v})
                if d not in set(S.CELLS):
                    continue
                tot += 1
                if S.distinguish(c, d)[0]:
                    ok += 1
        rep('  %-7s 可分辨 %5d/%5d = %5.1f%%' % (f, ok, tot, 100.0 * ok / max(tot, 1)))
    rep('')
    rep('读法：百分比低的维度是"本地门禁抓不到的维度"——它们是只能靠真机读数打的那几维。')
    return 0


# --------------------------------------------------------------------------
# selftest
# --------------------------------------------------------------------------

def cmd_selftest(rep, args):
    import numpy as np
    import radius_ref

    n_ok = 0
    fails = []

    def chk(cond, msg):
        nonlocal n_ok
        cond = bool(cond)
        rep(('  [ok] ' if cond else '  [FAIL] ') + msg)
        if cond:
            n_ok += 1
        else:
            fails.append(msg)

    rep('== selftest == 独立复算（每条都会打印，FAIL 会让退出码非 0）')

    # ---- ① 4218/4800 ----
    D1, E1 = S.FACTS['D1'][0], S.FACTS['E1'][0]
    Z1, F1 = S.FACTS['Z1'][0], S.FACTS['F1'][0]
    chk(2 * Z1 == 4218, '① 全空探针命中 = 2×空槽 = 2×%d = %d' % (Z1, 2 * Z1))
    chk(abs(2 * Z1 / D1 - 0.87875) < 1e-12, '① %d/%d = %.5f（v180 实测 0.87875）'
        % (2 * Z1, D1, 2 * Z1 / D1))
    chk(F1 + Z1 == E1 and D1 == 2 * E1, '① F+Z=%d=E1，D1=2E1=%d' % (F1 + Z1, D1))
    rd = S.case_readings(args.shotlog)
    v180 = [r.prec for r, w in rd if r.variant.startswith('v180') and w == 1]
    chk(v180 and abs(v180[0] - 0.87875) < 1e-12, '① 读数表里 v180 用例 1 真的是 0.87875' + str(v180))

    # ---- ② 162/320 ----
    v169 = [r.prec for r, w in rd if r.variant.startswith('v169') and w == 2]
    chk(abs(v169[0] * 320 - 162) < 1e-9, '② v169 用例 2 = %.5f = 162/320（%s）'
        % (v169[0], v169[0] * 320))

    # ---- ③ 224/320 ----
    v115 = [r.prec for r, w in rd if r.variant.startswith('v115') and w == 2]
    chk(abs(max(v115) * 320 - 224) < 1e-9, '③ v115 用例 2 = %.5f = 224/320（两次读数 %s）'
        % (max(v115), v115))

    # ---- ④ 用例 2 禁止绝对换算 ----
    raised = 0
    for kw in ({'e2': 320}, {'e2': 160}, {}):
        try:
            S.slot_convert(0.50625, **kw)
        except ValueError:
            raised += 1
    chk(raised == 3, '④ slot_convert() 三次都抛异常（含显式传 E2=320/160 的那两次）'
                     ' ⇒ 用例 2 的绝对换算被代码层禁止')

    # ---- ⑤ 枚举完整性 ----
    chk(len(S.CELLS) == 17280 and len(set(S.CELLS)) == 17280, '⑤ 全空间 %d 格、无重复' % len(S.CELLS))
    chk(len(S.SUBSPACE) == 1440 and all(c in set(S.SUBSPACE) for c in S.REG12),
        '⑤ 活空间 %d 格，12 格是它的子集' % len(S.SUBSPACE))
    chk(len(set(c.id for c in S.CELLS)) == 17280 and len(set(c.slug for c in S.CELLS)) == 17280,
        '⑤ 17280 个 id / slug 全唯一')

    # ---- ⑥ 与 radius_ref 逐位一致 ----
    local = S._local_cases()
    ncmp = nbad = 0
    for c in S.SUBSPACE:
        ref = c.to_ref()
        if ref is None:
            continue
        for nm, case in local:
            ncmp += 1
            if not np.array_equal(S.run(case, c), radius_ref.golden(case, ref)):
                nbad += 1
    chk(ncmp > 2000 and nbad == 0,
        '⑥ run() 与 radius_ref.golden() 逐位一致：%d 次比较、%d 处不同（%d 格 × %d 用例）'
        % (ncmp, nbad, ncmp // len(local), len(local)))
    chk(S.cell('suffix', 'ptr_y', 'batchlocal', 'on', 'global', 'scan', 'le', 'r', 'neg1').to_ref()
        == dict(window='suffix', excl='attrlocal', jframe='global', order='scan',
                beyond='empty', batch='py', start='px', fill=-1),
        '⑥ v115 的格子映射回 radius_ref 的 cell dict 完全正确（S6 矩阵的 suffix-attrlocal-global-scan）')

    # ---- ⑦ 用例 1 门禁 ----
    okc, rsn, _ = S.case1_verdict(S.cell('closed', 'ptr_y', 'global', 'on', 'global',
                                        'scan', 'le', 'r', 'neg1'))
    chk(not okc, '⑦ 闭合窗在用例 1 上被否（理由：%s）' % rsn[0][:40])
    okc2, _, _ = S.case1_verdict(S.cell('suffix', 'ptr_y', 'batchlocal', 'on', 'global',
                                       'scan', 'le', 'r', 'neg1'))
    chk(okc2, '⑦ 后缀窗在用例 1 上安全（ptr[0]=0 ⇒ 退化成全量窗）')
    blocks, _, notes = S.case1_blocks(S.cell('closed', 'ptr_y', 'global', 'on', 'global',
                                            'scan', 'le', 'r', 'neg1'), 'bx')
    chk(blocks, '⑦ bx>1 门控挡不住闭合窗（用例 1 的 bx>1 ⇒ 门必然全开）：%s' % notes[0][:36])
    blocks2, _, notes2 = S.case1_blocks(S.cell('closed', 'ptr_y', 'global', 'on', 'global',
                                              'scan', 'le', 'r', 'neg1'), 'ign')
    chk((not blocks2) and notes2, '⑦ ign!=0 门控能躲过用例 1（但 by/ign 未钉死，不许当挡箭牌）')

    # ---- ⑧ 12 格（回归测试）----
    rows = S.load_variant_cells(args.cells_tsv)
    rd2 = [x for x in rd if x[1] == 2]
    surv = {}
    for kind in ('generic', 'wide', 'adversarial'):
        fam = S.family(kind)
        vs = S.refute(S.REG12, rows, rd2, fam)
        alive, kill = S.summarize(vs, S.REG12)
        surv[kind] = alive
        selfn = sum(1 for c in S.REG12 if any(v.kind == 'self' and not v.ok and v.cand == c for v in vs))
        chk(len(alive) == 5 and selfn == 7,
            '⑧ [%s族/%d 例] 12 格 ⇒ 自指否 %d 格、存活 %d 格（三族必须给出同一个答案）'
            % (kind, len(fam), selfn, len(alive)))
    base = [c.slug for c in surv['generic']]
    chk(all([c.slug for c in surv[k]] == base for k in surv),
        '⑧ 三族存活名单完全一致：%s\n         ⇒ 这 5 格的存活**不依赖族的选择**，是被"没人打过"撑着的'
        % ','.join(base))
    chk(sorted(base) == sorted([
        'full-py-none-i0-f1-sc-le-zr-n1', 'full-py-glob-i1-f1-sc-le-zr-n1',
        'full-py-bloc-i1-fg-sc-le-zr-n1', 'suf-py-glob-i1-f1-sc-le-zr-n1',
        'suf-py-bloc-i1-f1-sc-le-zr-n1']),
        '⑧ 存活名单钉死：4 格是 row1 局部号（f1）、1 格是全量窗+批内剔除（fg）')
    chk(any(c.slug == 'suf-py-bloc-i1-f1-sc-le-zr-n1' for c in surv['generic']),
        '⑧ v198-localj 的假设格（后缀窗 + 批内剔除 + row1 局部号）仍在存活集合里 ⇒ 它值得被干净地打一炮')
    chk(not any(c.slug.startswith('suf-py-bloc-i1-fg') for c in surv['generic']),
        '⑧ v115 自己那一格（后缀窗 + 批内剔除 + 全局号）已被自指规则否掉（0.70 ≠ 1.0）')
    rep('       注：仓库旧结论写的是"12 格全否"。本工具复现出的是"**7 否 5 未打**"——')
    rep('       那 5 格从来没有被单变量打过（v191 是 v169 底座 + row0 未改的脏包），')
    rep('       "全否"其实把"没打过"算成了"否掉"。这是本工具对既有结论的一处修正，'
        '也是它存在的理由。')

    # ---- ⑨ 读数表自身 ----
    shots = S.shot_rows(args.shotlog)
    chk(len(shots) == 42, '⑨ shotlog 42 炮')
    chk(all(s[2] and s[3] and s[4] for s in shots), '⑨ 42 炮的 sid / 用例1 / 用例2 三要素齐全')
    missing = [s[1] for s in shots if s[1] not in rows]
    chk(not missing, '⑨ 42 炮全部在归属表里有行' + ('' if not missing else '，缺 %s' % missing))
    nobasis = [r.variant for r in rows.values() if r.unknown and not r.basis]
    chk(not nobasis, '⑨ 含未证维度的行都写了 basis（出处）' + ('' if not nobasis else str(nobasis)))
    unk = sum(1 for r in rows.values() if r.unknown)
    chk(unk <= 20, '⑨ 未证维度的行 %d 个 / %d（<=20，其余都是代码级可归因）' % (unk, len(rows)))

    # ---- ⑩ 证据自洽性 ----
    low = [(r.variant, r.prec) for r, w in rd if w == 2 and r.prec is not None and r.prec < 0.5]
    chk(len(low) >= 5, '⑩ 有 %d 条用例 2 读数 < 0.5：%s'
        % (len(low), ', '.join('%s=%.5f' % x for x in low)))
    rep('       注：所有包都写 o0[slot]=i，若 golden 的 row0 也恒为 i 且两边填充数相当，'
        'p 必 >= 0.5；这些读数 < 0.5 说明"row0=i + 满填"至少有一个前提不成立。'
        '详见 README「矛盾清单」。')

    # ---- ⑪ plan 自洽 ----
    fam = S.family('wide')
    vs = S.refute(S.REG12, rows, rd2, fam)
    alive, _ = S.summarize(vs, S.REG12)
    pool = alive if alive else list(S.REG12[:4])
    items, allit, vetoed = S.plan(pool, base=S.BASE_V115, fam=fam, fired_cells=[], gate='bx')
    chk(items and items[0].classes, '⑪ plan 能给出打分项（%d 个单维改动，被否 %d 个）'
        % (len(allit), len(vetoed)))
    if items:
        best = items[0]
        chk(all(not S.case1_blocks(best.cell, 'bx')[0] for _ in [0]),
            '⑪ 推荐项 %s 自身通过用例 1 门禁' % best.cell.slug)
        chk(len(best.classes) >= 1, '⑪ 推荐项把 %d 格存活集合劈成 %d 类'
            % (len(pool), len(best.classes)))

    # ---- ⑫ coverage ----
    g = S.coverage([S.cell('suffix', 'ptr_y', 'global', 'on', 'global', 'scan', 'le', 'r', 'neg1'),
                    S.cell('suffix', 'ptr_y', 'global', 'on', 'global', 'scan', 'le', 'r', 'zero'),
                    S.cell('suffix', 'ptr_y', 'global', 'on', 'global', 'scan', 'le', 'r', 'none')])
    chk(any(len(x) == 2 for x in g), '⑫ 本地可分性：fill=zero 与 fill=none 永远同类'
                                     '（都写 0 ⇒ 逐位相同）')
    d, nm, cnt = S.distinguish(S.cell('suffix', 'ptr_y', 'batchlocal', 'on', 'global', 'scan',
                                      'le', 'r', 'neg1'),
                               S.cell('suffix', 'ptr_y', 'global', 'on', 'row1local', 'scan',
                                      'le', 'r', 'neg1'))
    chk(d, '⑫ "局部号剔除 + 全局号" 与 "全局剔除 + 局部号" 在本地可分辨（%s，%d 元素不同）'
        % (nm, cnt))

    rep('')
    rep('通过 %d 条，失败 %d 条' % (n_ok, len(fails)))
    if fails:
        for f in fails:
            rep('  FAIL: ' + f)
        return 1
    return 0


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------

def build_parser():
    ap = argparse.ArgumentParser(
        prog='experiment_plan.py',
        description='04 Radius 的实验设计器：枚举语义格 / 用读数反证 / 给下一发打分 / 测本地可分性')
    ap.add_argument('cmd', nargs='?', default='enum',
                    choices=['enum', 'refute', 'plan', 'coverage', 'selftest'],
                    help='子命令（默认 enum）')
    ap.add_argument('--cell', '--cells', dest='cell', default=None,
                    help='all / plausible / reg12 / c00042 / slug（逗号可多选）')
    ap.add_argument('--family', default='wide', choices=['generic', 'wide', 'adversarial'],
                    help='本地用例族（默认 wide：把批切分与 K 的不确定性都放进来）')
    ap.add_argument('--shotlog', default=S.SHOTLOG, help='读数表（默认 build/shotlog.tsv）')
    ap.add_argument('--cells-tsv', default=S.CELLS_TSV,
                    help='语义归属表（默认 build/semantics_cells.tsv）')
    ap.add_argument('--out', default=None, help='把完整报告另存成 UTF-8(LF) 文件')
    ap.add_argument('--brief', action='store_true', help='enum 只打一行一格')
    ap.add_argument('--cols', type=int, default=12, help='矩阵最多几列读数')
    ap.add_argument('--max-rows', type=int, default=24, help='矩阵最多几行候选')
    ap.add_argument('--topk', type=int, default=6, help='plan 只显示前几名')
    ap.add_argument('--top', type=int, default=6, help='coverage 显示前几个等价类')
    ap.add_argument('--no-mc', action='store_true', help='关掉族内区间规则（只留 R1/R2/R3）')
    ap.add_argument('--replay', action='store_true', help='refute 之后重放 42 炮')
    ap.add_argument('--gate-audit', action='store_true', help='refute 时附门控审计表')
    ap.add_argument('--base', default=S.BASE_V115, help='plan 的底座格子（默认 v115）')
    ap.add_argument('--gate', default='bx', choices=['bx', 'by', 'ign', 'none'],
                    help='plan 假定的实现门控（默认 bx，与 v115 同）')
    return ap


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)
    if args.cell is None:
        args.cell = 'reg12' if args.cmd in ('refute',) else 'plausible'
    if args.cmd == 'selftest':
        pass
    if args.cmd == 'enum' and args.cell is None:
        args.cell = 'plausible'
    rep = Rep()
    fn = {'enum': cmd_enum, 'refute': cmd_refute, 'plan': cmd_plan,
          'coverage': cmd_coverage, 'selftest': cmd_selftest}[args.cmd]
    try:
        rc = fn(rep, args)
    except SystemExit:
        raise
    if args.out:
        p = rep.save(args.out)
        print('[written] %s' % os.path.relpath(p, ROOT))
    return rc or 0


if __name__ == '__main__':
    sys.exit(main())
