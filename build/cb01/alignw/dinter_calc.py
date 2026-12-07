# -*- coding: utf-8 -*-
"""DINTER.md 的唯一验证器。只算四件事：
  A. `disint` 的定价复核（它是 prep 之外的一项，0.888 / 0.591）
  B. 若「删造表」真能兑现，值多少（fixed B 与 re-swept B 两档）
  C. 缺口构成在「disint 作废」之后怎么重新分摊（可达上限从 rung3 掉到 rung2）
  D. 竞品逐查询 op 计数（只数它的向量 op 条数，不当性能证据）
"""
import math

BETA, T0A, PREP = 0.0812, 3.466, 1.381
ZAOBAO, YFILL, PDMA = 0.798, 0.373, 0.210        # FACTS §63.7 三分解，闭合到 1.381
DISINT = {'c1': 0.888, 'c2': 0.591, 'c7': 0.888, 'c8': 0.591}
CQ = {'c1': 0.3727, 'c2': 0.1780, 'c7': 0.4060, 'c8': 0.2360}
TBEST = {'c1': 5.130, 'c2': 4.527, 'c7': 5.197, 'c8': 4.660}
M = {'c1': 75, 'c2': 20, 'c7': 75, 'c8': 20}

def score(t, tb): return 100.0 / (1.0 + math.log(t / tb) / math.log(1.5))
def T(c, B, cq=None, prep=PREP, disint=None):
    q = CQ[c] if cq is None else cq
    d = DISINT[c] if disint is None else disint
    return T0A + BETA * B + prep + d + (-(-M[c] // B)) * q

print('=' * 92)
print('A. prep 三分解闭合 + disint 独立于 prep')
print('=' * 92)
print('  造表 %.3f + y 预填 %.3f + 点 DMA %.3f = %.3f  (PREP = %.3f, 残差 %+.4f)'
      % (ZAOBAO, YFILL, PDMA, ZAOBAO + YFILL + PDMA, PREP, ZAOBAO + YFILL + PDMA - PREP))
print('  disint 不在 prep 里：D=3 %.3f µs（3×Gather）／D=2 %.3f µs（2×Gather）' % (DISINT['c1'], DISINT['c2']))
print('  ⇒ 二者是**并列**的两项，不能互相顶替（MICRO.md §3.4 的旧归属已撤回）')

print('\n' + '=' * 92)
print('B. 「删造表」的兑现价值：fixed B=20 与 re-swept B 两档')
print('=' * 92)
print(' 假设：造表 0.798 → 0.035 µs（4 条 Add<int32> × 448 lane × 0.035 cycle/lane = 62.7 cycle，'
      'price 见 BROAD.md §4.2）')
for label, prep2 in (('fixed B=20', PREP - ZAOBAO + 0.035),):
    print('\n  ── %s（prep %.3f -> %.3f）──' % (label, PREP, prep2))
    print('  %-4s %-9s %-9s %-9s %-9s %-9s %-8s' % ('格', 'T(旧)', 'T(新)', 'Δµs', '分(旧)', '分(新)', 'Δ分'))
    tot = 0.0
    for c in ('c1', 'c2', 'c7', 'c8'):
        a = T(c, 20); b = T(c, 20, prep=prep2)
        sa, sb = score(a, TBEST[c]), score(b, TBEST[c])
        tot += sb - sa
        print('  %-4s %-9.3f %-9.3f %-9.3f %-9.2f %-9.2f %-8.2f' % (c, a, b, b - a, sa, sb, sb - sa))
    print('  %-4s %-9s %-9s %-9s %-9s %-9s %-8.2f' % ('Σ', '', '', '', '', '', tot))
    print('  ⇒ 均分 **%+.3f**' % (tot / 8))

print('\n  ── re-swept B：对每格重新扫 B=1..20 取最优 ──')
print('  %-4s %-9s %-7s %-9s %-7s %-9s %-8s' % ('格', 'T@B*旧', 'B*旧', 'T@B*新', 'B*新', '分(新)', 'Δ分'))
tot2 = 0.0; newopt = {}
for c in ('c1', 'c2', 'c7', 'c8'):
    bo = min(range(1, 21), key=lambda B: T(c, B))
    bn_ = min(range(1, 21), key=lambda B: T(c, B, prep=PREP - ZAOBAO + 0.035))
    to_, tn_ = T(c, bo), T(c, bn_, prep=PREP - ZAOBAO + 0.035)
    s0, s1 = score(T(c, 20), TBEST[c]), score(tn_, TBEST[c])
    tot2 += s1 - s0; newopt[c] = (bn_, tn_, s1)
    print('  %-4s %-9.3f %-7d %-9.3f %-7d %-9.2f %-8.2f' % (c, to_, bo, tn_, bn_, s1, s1 - s0))
print('  ⇒ 均分 **%+.3f**（相对现在的 B=20 基线）' % (tot2 / 8))

print('\n' + '=' * 92)
print('C. 「disint 不可删」之后，缺口怎么重分（BROAD.md §E 的台阶表要改）')
print('=' * 92)
# rung0 : 只重扫 B（v1608 那一发）
# rung1 : 再把 cq 压到紧凑价 125 cycle = 0.0693 µs
# rung2 : 再把造表 0.798 -> 0.035
# rung3 : 再把 disint -> 0   ★ 本文件判定它作废
BASE_SUM = sum(score(T(c, 20), TBEST[c]) for c in ('c1', 'c2', 'c7', 'c8'))
print('  基线 = v940 现状（四格全 B=20）: Σ4 分 = %.2f（八格等权 ⇒ 本表所有 Δ 都已是"均分"口径）' % BASE_SUM)
print('  ⚠️ 不把 Σ4/8 当"均分"报：真均分 33.595 含另外四格；本表只算增量。')

CQ_FAST = 125 / 1803.0
def rung(cq, prep, disint_off, pinB=None):
    tot = 0.0; det = []
    for c in ('c1', 'c2', 'c7', 'c8'):
        q = CQ[c] if cq is None else cq
        d = 0.0 if disint_off else DISINT[c]
        def tt(B): return T0A + BETA * B + prep + d + (-(-M[c] // B)) * q
        cand = [pinB[c]] if pinB else range(1, 21)
        best = min(cand, key=tt)
        t = tt(best)
        tot += score(t, TBEST[c]); det.append((c, best, t, score(t, TBEST[c])))
    return tot, (tot - BASE_SUM) / 8, det

B20 = {'c1': 20, 'c2': 20, 'c7': 20, 'c8': 20}
V1608 = {'c1': 20, 'c2': 8, 'c7': 20, 'c8': 8}
rows = [
    ('基线 v940（四格全 B=20）',           None,    PREP,                  False, B20),
    ('rung0 = v1608（只 c2/c8 降到 8）',   None,    PREP,                  False, V1608),
    ('rung0+ = B 连续重扫到每格最优',        None,    PREP,                  False, None),
    ('rung1  cq -> 125 cycle',            CQ_FAST, PREP,                  False, None),
    ('rung2  + 造表向量化(0.798->0.035)',  CQ_FAST, PREP - ZAOBAO + 0.035, False, None),
    ('rung3  + disint -> 0  ★作废',        CQ_FAST, PREP - ZAOBAO + 0.035, True,  None),
]
print('  %-32s %-9s %-9s %s' % ('台阶', 'Σ4 分', 'Δ均分', '逐格（B, µs, 分）'))
prev = None
for name, cq, prep, off, pin in rows:
    tot, d, det = rung(cq, prep, off, pin)
    cells = '  '.join('%s(B%d %.3f→%.1f)' % (c, b, t, sc) for c, b, t, sc in det)
    print('  %-32s %-9.2f %-9s' % (name, tot, ('—' if prev is None else '%+.2f' % d)))
    print('        %s' % cells)
    prev = d
r0 = rung(None, PREP, False, V1608)[1]
r0p = rung(None, PREP, False)[1]
r2 = rung(CQ_FAST, PREP - ZAOBAO + 0.035, False)[1]
r3 = rung(CQ_FAST, PREP - ZAOBAO + 0.035, True)[1]
print('\n  ⇒ v1608 这一发 = **%+.2f**；把 B 连续化再得 %+.2f（合计 %+.2f）' % (r0, r0p - r0, r0p))
print('  ⇒ 可达上限：rung3 **%+.2f 作废**，真顶是 rung2 **%+.2f**' % (r3, r2))
print('  ⇒ 作废掉的那 **%+.2f** 就是 BROAD.md §4.3 的 rung3「删解交错 +10.82」（同口径下 +10.47，差在造表残留 0.035）' % (r3 - r2))
print('  ⇒ 结论：**缺口 53%% 的那一笔不是手艺问题，是输入布局问题**；可达上限从 rung3 掉到 rung2，但仍然有 %+.2f' % r2)

print('\n' + '=' * 92)
print('D. 竞品逐查询向量 op 计数（只数条数，不当性能证据 —— 本机无 NPU）')
print('=' * 92)
ops = [
    ('Adds(distLocal, pointsXLocal, y1, n)', '1', '平面0 减 y1'),
    ('Adds(tempLocal, pointsXLocal[numLocalPoints], y2, n)', '1', '平面1 减 y2（**SoA 第二平面**）'),
    ('Mul(distLocal, distLocal, distLocal, n)', '1', '平方'),
    ('Mul(tempLocal, tempLocal, tempLocal, n)', '1', '平方'),
    ('Add(distLocal, distLocal, tempLocal, n)', '1', '相加 = d2'),
    ('CompareScalar(maskUint8, distLocal, r, LT, n)', '1', '掩码（注意 LT，我们契约是 LE）'),
    ('Duplicate(indexYTensor, pointIdxAbs, n)', '1', '查询号直填，**无需压实**'),
    ('CreateVecIndex(indexXTensor, ptrXLeft, n)', '1', '★ 0,1,2,... 现场生成 ⇒ **不需要造表**'),
    ('GatherMask(indexXTensor, indexXTensor, mask, ..., selectCnt)', '1', '原地压实'),
]
for a, b, c in ops:
    print('   %-58s %s  %s' % (a, b, c))
print('   ⇒ 合计 **9 条向量 op / 查询**，其中 **1 条是 CreateVecIndex**（替代我们 0.798 µs 的 SetValue 造表）')
print('   ⇒ 另有 **2 次 DataCopyPad 出（L165-166）+ 3 道 PIPE_ALL（L159/163/168）/ 查询**')
print('   ⇒ `SetValue` 出现 **0** 次；`Gather` 出现 **0** 次（只有 GatherMask）；无步长表、无解交错')
print('   ⇒ 但它的输入是平面分开的：L126 `xGm[numPointsX + ptrXLeft]` —— 第二平面整体偏移 numPointsX')
