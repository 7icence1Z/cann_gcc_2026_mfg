# -*- coding: utf-8 -*-
"""`RadiusRunSegVecF32` 的**逐批执行计数 + `rowOK` 去掉 `!a.seg` 后的逐字节等价性**。

新建脚本（不是常设门禁）。**不动 `ops/` 里任何一个字节**：内核源码在内存里打探针/改门，
写进 `build/cb01/segvec/_attempt/` 的临时 TU，用与门禁完全相同的 shim + driver 编可执行。

## 它回答的三个问题（对应 plan-a 交给 lead 的 Q4）

1. **c2 的逐批循环体真的执行几次？** —— 探针打在 L1911 循环体里，打印
   `b / bx / by / rb / n0 / head / qlo / qhi`。判题口径 `bn=40` 下每核 1 条查询
   ⇒ 预期**每核恰好 1 次**（不是 `by` 次）。这是"多批是否把体乘了 `bx`/`by` 倍"的直接读数。
2. **二分几次？** —— 探针打在 L1909 的二分体内，每轮一行 ⇒ "`lookup_py` 轮数"。
3. **`rowOK` 的 `!a.seg` 是数学约束还是没人做过？** —— 变体 B 把那一项摘掉，
   与不变体 A 在同一 fixture 上逐字节比 `out`。**A==B ⇒ 行号/槽号映射与批号无关**
   （`qi = qbase + q`、`qrow = qi*kk`、`g = nbase + sel` 三处都与批号无关），
   `v1231-idrow/NOTES.md` L106「`nbase` 与 `ptr_x/ptr_y` 的映射不同 ⇒ `g` 要换一套算法」
   这条**排除理由不成立**。同时报 `m4 向量写` 真的执行了多少次（防"门开了但没跑"）。

## 用法
    python -B build\\cb01\\segvec\\cov2.py
退出码 0 = 报告生成成功（这是覆盖/等价性报告，不判 PASS/FAIL）。
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
PKG = 'v1231-idrow'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL
OUTD = os.path.join(HERE, '_attempt', 'cov2')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

PFX = '[SEGVEC]'
PC_DEFS = (
    '#include <cstdio>\n#include <cstdint>\n'
    '#define ' + PFX[1:-1] + '_FMT_SEG "' + PFX + ' bat b=%ld bx=%ld by=%ld rb=%ld n0=%ld head=%ld'
    ' qlo=%ld qhi=%ld n=%ld qs0=%ld qs1=%ld\\n"\n'
    '#define ' + PFX[1:-1] + '_FMT_BIN "' + PFX + ' bin lo=%ld hi=%ld mid=%ld py=%ld qs0=%ld\\n"\n'
    '#define ' + PFX[1:-1] + '_FMT_CHK "' + PFX + ' chk q0=%ld q1=%ld seg=%d ign=%d segGate=%d'
    ' k=%ld ntab=%u nb=%ld nq=%ld bs=%d aln=%ld nslot=%ld rowOK=%d\\n"\n'
    '#define ' + PFX[1:-1] + '_FMT_M4  "' + PFX + ' m4 q0=%ld q1=%ld m4=%ld nh=%ld cntq=%ld qi=%ld\\n"\n'
    '#define ' + PFX[1:-1] + '_FMT_GS  "' + PFX + ' gs qs0=%ld qs1=%ld n0=%ld head=%ld n=%ld\\n"\n'
)

A_SEG = ('        if (!RadiusGridScan<DD, false>(ax, qlo, qhi, a0, b0, a1, b1)) { return false; }')
P_SEG = ('        { std::fprintf(stderr, SEGVEC_FMT_SEG, (long)b, (long)a.bx, (long)a.by, (long)rb,'
         ' (long)ax.n0, (long)ax.head, (long)qlo, (long)qhi, (long)ax.n, (long)qs0, (long)qs1); }\n'
         + A_SEG)

A_BIN = ('        if (a.py[mid] <= qs0) { lo = mid; } else { hi = mid - 1; }')
P_BIN = ('        { std::fprintf(stderr, SEGVEC_FMT_BIN, (long)lo, (long)hi, (long)mid,'
         ' (long)a.py[mid], (long)qs0); }\n'
         + A_BIN)

A_ROW = '&& (a.k > 0) && (a.k <= 256) && (a.k % 4 == 0) && (ntab >= 8u);'
P_ROW = (A_ROW + '\n'
         '            { std::fprintf(stderr, SEGVEC_FMT_CHK, (long)a.q0, (long)a.q1, (int)a.seg,'
         ' (int)a.ignSame, (int)segGate, (long)a.k, (unsigned)ntab, (long)NB, (long)nq, (int)bs,'
         ' (long)(reinterpret_cast<uint64_t>(a.o0) & 31u), (long)nslot, (int)rowOK); }')

A_M4 = ('                                        Cast(sk.u1[t], gall[(uint32_t)done],'
        ' RoundMode::CAST_NONE, (int32_t)m4);')
P_M4 = (A_M4 + '\n'
        '                                        { std::fprintf(stderr, SEGVEC_FMT_M4, (long)a.q0,'
        ' (long)a.q1, (long)m4, (long)nh, (long)cntq, (long)qi); }')

A_GS = '    const int64_t msk = (DD == 3) ? 7 : 3;   // 32B/(DD*4B) 下取整：D2⇒4 点、D3⇒8 点'
P_GS = ('    { std::fprintf(stderr, SEGVEC_FMT_GS, (long)qs0, (long)qs1, (long)a.n0, (long)a.head,'
        ' (long)a.n); }\n' + A_GS)

# 变体 B：把 `rowOK` 里的 `(!a.seg) &&` 摘掉（其余一字不动）
SEG_OLD = 'bs && sk.burst && (!a.seg) && (!a.ignSame)'
SEG_NEW = 'bs && sk.burst && (!a.ignSame)'


def build(drop_seg):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    if drop_seg:
        if core.count(SEG_OLD) != 1:
            raise SystemExit('rowOK 的 seg 那一项在源码里出现了 %d 次（应为 1），拒绝出报告。'
                             % core.count(SEG_OLD))
        core = core.replace(SEG_OLD, SEG_NEW)
    for name, anchor, repl in [('segvec-batch', A_SEG, P_SEG),
                               ('bisect', A_BIN, P_BIN),
                               ('rowOK', A_ROW, P_ROW),
                               ('m4', A_M4, P_M4),
                               ('gridscan-entry', A_GS, P_GS)]:
        n = core.count(anchor)
        if n != 1:
            raise SystemExit('探针锚点 `%s` 命中 %d 次（应为 1）：内核结构与预期不符，拒绝出报告。'
                             % (name, n))
        core = core.replace(anchor, repl)
    parts = ['// 自动生成，勿手改（build/cb01/segvec/cov2.py）  %s  %s'
             % (PKG, '[B: rowOK 去掉 !a.seg]' if drop_seg else '[A: 原样]'),
             ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             shim, 'using namespace AscendC;', PC_DEFS,
             '#define RADIUS_HAVE_VEC 1', core, drv]
    tag = 'B' if drop_seg else 'A'
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('探针版编译失败（%s）' % tag)
    return exe


# n / m / D / k / r / dtype / bx / by / ign / why
CASES = [
    ('c2-judge-shape', 448, 20, 2, 16, 6.0, 'f32', 3, 2, False, '判题 c2 的 n=448/m=20 量级'),
    ('c2-bx20-by20', 448, 20, 2, 16, 6.0, 'f32', 20, 20, False, '批数顶满 m（最坏二分深度）'),
    ('c2-big-n', 4097, 20, 2, 16, 6.0, 'f32', 3, 1, False, '大 n 单 y 批（对照）'),
    ('c2-dense', 1024, 64, 2, 32, 2.0, 'f32', 4, 4, False, '较密（看 `bs`/`segGate` 拦在哪一条）'),
    ('c2-fatbag', 448, 20, 2, 32, 30.0, 'f32', 3, 2, False, '很密（强制 nhx>=8 走 m4 向量写）'),
    ('c2-fatbag-bn64', 1024, 64, 2, 32, 25.0, 'f32', 4, 4, False, '很密 + 每核 1~2 查询'),
    ('c2-ignSame', 448, 20, 2, 16, 6.0, 'f32', 3, 2, True, 'ignore_same_index=1（应仍被 ignSame 门挡住）'),
]


def parse(err):
    d = dict(bat=[], bin=[], chk=[], m4=[], gs=[])
    for ln in (err or '').split('\n'):
        ln = ln.strip()
        if not ln.startswith(PFX):
            continue
        body = ln[len(PFX):].strip()
        head = body.split(' ', 1)[0]
        kv = {}
        for it in body.split():
            if '=' in it:
                k, v = it.split('=', 1)
                try:
                    kv[k] = int(v)
                except ValueError:
                    pass
        if head in ('bat', 'bin', 'chk', 'm4', 'gs'):
            d[head].append(kv)
    return d


def run_case(exe, row, bn):
    (nm, n, m, d, k, r, dt, bx, by, ign, why) = row
    seed = ((zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7) & 0xFFFF
    _nm, c = ab.case_of(nm, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=False,
                        half=400, bx=bx, by=by)
    out = os.path.join(OUTD, 'out.%s.bn%d.txt' % (nm, bn))
    _raw, err = ab.run(exe, c, out, bn)
    with open(out, 'rb') as f:
        blob = f.read()
    return parse(err), blob


def main():
    exeA = build(False)
    exeB = build(True)
    print('== `RadiusRunSegVecF32` 逐批计数 + `rowOK` 去 `!a.seg` 逐字节等价性 ==')
    print('  内核 = ops/radius/%s/op_kernel/radius.cpp' % PKG)
    print('  A = 原样（只插探针）；B = A + 把 `rowOK` 的 `(!a.seg) &&` 摘掉')
    print('')
    bad = []
    for bn in (1, 40):
        print('-- bn=%d %s' % (bn, '（判题拓扑）' if bn == 40 else '（常设门禁拓扑）'))
        for row in CASES:
            nm = row[0]
            try:
                da, blobA = run_case(exeA, row, bn)
                db, blobB = run_case(exeB, row, bn)
            except Exception as e:                                   # noqa: BLE001
                print('   %-16s 运行失败：%s' % (nm, e))
                bad.append(nm)
                continue
            same = (blobA == blobB)
            nb = len(da['bat'])
            ng = len(db['bat'])
            print('   %-16s A: 批体 %2d 次 / GridScan %2d 次 / 二分 %2d 轮 / m4 %2d 次 |'
                  ' B: 批体 %2d / m4 %2d | out %s'
                  % (nm, nb, len(da['gs']), len(da['bin']), len(da['m4']),
                     ng, len(db['m4']), '逐字节相同' if same else '**不同**'))
            if not same:
                bad.append('%s.bn%d' % (nm, bn))
            for kv in db['bat'][:4]:
                print('        B 批体: b=%d bx=%d by=%d rb=%d n0=%d head=%d qlo=%d qhi=%d n=%d'
                      % (kv['b'], kv['bx'], kv['by'], kv['rb'], kv['n0'], kv['head'],
                         kv['qlo'], kv['qhi'], kv['n']))
            for kv in db['m4'][:4]:
                print('        B m4: m4=%d nh=%d cntq=%d qi=%d' % (kv['m4'], kv['nh'],
                                                                  kv['cntq'], kv['qi']))
            rok = [kv for kv in db['chk'] if kv.get('rowOK')]
            if not rok and db['chk']:
                rok = db['chk'][:1]
            if rok:
                kv = rok[0]
                print('        B chunk: rowOK=%d seg=%d ign=%d k=%d ntab=%d nq=%d nslot=%d aln=%d'
                      % (kv['rowOK'], kv['seg'], kv['ign'], kv['k'], kv['ntab'], kv['nq'],
                         kv['nslot'], kv['aln']))
        print('')
    print('== 结论口径 ==')
    print('  ① 「A 批体次数」= `RadiusRunSegVecF32` 的逐批循环体在本 fixture 上执行的次数；')
    print('     判题口径 bn=40 下它与核数/查询分片的关系见每行读数（c2 每核 1 条查询）。')
    print('  ② out `逐字节相同` ⇒ 摘掉 `!a.seg` 后写端向量化对多批**语义等价**（本地 shim 口径）；')
    print('     `B m4 > 0` ⇒ 新写端**真的执行了**（否则"相同"只是"门开了但没跑"）。')
    if bad:
        print('  ⇒ 有差/失败的：' + '、'.join(bad))
        return 1
    return 0


sys.exit(main())
