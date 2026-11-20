#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把 op_kernel/radius.cpp:303-313 的分核公式单独拿出来枚举（纯公式层面，不是硬件实验）。

kernel 原文（ops/radius/v218-wrapscan/op_kernel/radius.cpp）：
    :303  const int64_t bn = static_cast<int64_t>(GetBlockNum());
    :304  const int64_t bid = static_cast<int64_t>(GetBlockIdx());
    :309  args_.q0 = m * bid / bn;
    :310  args_.q1 = m * (bid + 1) / bn;
    :311  if (args_.q0 >= args_.q1) { return; }

本文只做三件事：
  (1) 满调度（bid = 0..bn-1 全部执行）时，覆盖的查询集合是不是恰好 [0, m)；
  (2) 相邻块/任意两块写的查询区间是否相交（相交 ⇒ 有可能互相覆盖）；
  (3) 只执行前 t 个块（模拟"框架实际只调度了 t 个 AIV，但 GetBlockNum() 报 bn"）时，
      哪些查询没有任何块负责。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def ranges(m, bn):
    """返回 [(bid, q0, q1), ...]；q0>=q1 的块在 kernel 里直接 return（不写任何槽）。"""
    out = []
    for bid in range(bn):
        q0 = m * bid // bn          # C 整数除法（m,bid,bn 均非负，与 kernel 一致）
        q1 = m * (bid + 1) // bn
        out.append((bid, q0, q1))
    return out


def covered(m, bn, t=None):
    """t=None 表示所有块都执行；否则只执行 bid=0..t-1。"""
    cs = set()
    for bid, q0, q1 in ranges(m, bn):
        if t is not None and bid >= t:
            continue
        if q0 >= q1:
            continue
        cs.update(range(q0, q1))
    return cs


def main():
    lines = []
    w = lines.append

    w('# 一、满调度：覆盖集合 == [0, m)  （公式：sum_{bid} (q1-q0) = m 望远镜求和）')
    w('')
    w('| m | bn | q0(bid)/q1(bid) 片段 | 覆盖查询数 | 漏写查询 | 重复写查询 | 相交的块对 |')
    w('|---|---|---|---|---|---|---|')
    for m, bns in ((5, [1, 5, 20, 40, 48]), (7, [1, 3, 7, 40]), (2400, [1, 40, 48]),
                   (2400, [80]), (3, [40]), (1, [40])):
        for bn in bns:
            rs = ranges(m, bn)
            seg = ', '.join('%d:[%d,%d)' % (b, a, c) for b, a, c in rs
                            if m <= 7 and c > a) if m <= 7 else '(%d 个块，略)' % bn
            cov = covered(m, bn)
            miss = sorted(set(range(m)) - cov)
            dup = [q for q in range(m) if sum(1 for b, a, c in rs if a <= q < c) > 1]
            inter = 0
            for i in range(bn):
                for j in range(i + 1, bn):
                    a0, a1 = rs[i][1], rs[i][2]
                    b0, b1 = rs[j][1], rs[j][2]
                    if a0 < b1 and b0 < a1:
                        inter += 1
            w('| %d | %d | %s | %d/%d | %d | %d | %d |'
              % (m, bn, (seg or '—'), len(cov), m, len(miss), len(dup), inter))

    w('')
    w('# 二、满调度下 m=5、bn=40 的逐块展开（q0>=q1 的块在 kernel 里 return）')
    w('')
    w('| bid | q0 | q1 | 该块写哪些查询 |')
    w('|---|---|---|---|')
    for bid, q0, q1 in ranges(5, 40):
        w('| %d | %d | %d | %s |' % (bid, q0, q1,
                                     ('%d..%d' % (q0, q1 - 1)) if q1 > q0 else '（空，return）'))

    w('')
    w('# 三、只执行前 t 个块（模拟"GetBlockNum() 报 bn，但实际只有 t 个 AIV 跑起来"）')
    w('')
    w('| m | bn | t | 已覆盖 | 漏写查询数 | 漏写的是哪些查询 |')
    w('|---|---|---|---|---|---|')
    for m, bn in ((5, 40), (7, 40), (2400, 40)):
        for t in (bn * 3 // 4, bn - 1):
            cov = covered(m, bn, t)
            miss = sorted(set(range(m)) - cov)
            show = ('全部' if len(miss) == m else
                    ('%d..%d（连续尾段）' % (miss[0], miss[-1]) if
                     len(miss) == miss[-1] - miss[0] + 1 else '不连续'))
            w('| %d | %d | %d | %d/%d | %d | %s |'
              % (m, bn, t, len(cov), m, len(miss), show))

    w('')
    w('# 四、穷举校验（m=1..300, bn=1..300 全部组合）')
    w('')
    bad = 0
    checked = 0
    for m in range(1, 301):
        for bn in range(1, 301):
            rs = ranges(m, bn)
            cov = covered(m, bn)
            checked += 1
            if cov != set(range(m)):
                bad += 1
            # 任意两块不相交
            for i in range(bn - 1):
                if rs[i][2] > rs[i + 1][1]:
                    bad += 1
    w('- 组合数 `%d`；"覆盖 != [0,m)" 或 "相邻块区间相接处出现重叠" 的次数 = **%d**' % (checked, bad))
    w('- 说明：`q1(bid) == q0(bid+1)` 恒成立（同一个表达式），所以区间无缝衔接；')
    w('  `sum(q1-q0) = floor(m*bn/bn) - floor(m*0/bn) = m` 是望远镜求和 ⇒ 总数恰好 m。')

    txt = '\n'.join(lines) + '\n'
    p = os.path.join(HERE, 'partition_math.md')
    open(p, 'w', encoding='utf-8', newline='\n').write(txt)
    print(txt)
    print('wrote', p)
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
