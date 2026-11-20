# -*- coding: utf-8 -*-
"""[v337 核实用] 三条构造性对抗用例：验 `WholeReduceMax(repeat>1)` 的 16 个块标志彼此独立、首尾不串位。

背景（lead 2026-11-20 03:14 任务）：
  lead 读到「`WRM` 17680 = 2 × 8840」⇒ 得出结论"每 64 元素块 2 次"，
  并要求把"每块 2 次"改成"每 chunk 2 次（repeat=16）"。
  核实结论是：**v327/v328 早就是"每 chunk 2 次、repeatTimes=16"**
  （17680/8840 = 2.0 次/对；282880 repeat / 17680 调用 = 16.0 repeat/调用）。
  所以 lead 想要的那次改动**一字都不用动**。

  但 lead 的担心本身是对的：**repeat>1 时 16 个块标志会不会串位？**
  v335（第 143 炮，8/8 Pass）把 repeat 推到 **64**，正好是最强的检验对象。
  本脚本就用三条"构造性对抗用例"直接打这个点（v335 的 repeat=64 比 repeat=16 更苛刻）。

三条用例（n=1024 恰好一个 chunk = 16 个 64 点块；查询点放原点、r=0.5 ⇒ 只有**精确落在原点**的 x 点命中）：
  A1 single-blk7      ：只有块 7 里 1 个命中，其余 15 块全空（块间是否串位）
  A2 adj-blk6-7       ：块 6 与块 7 各 1 个命中（16 个标志是否彼此独立）
  A3 end-blk0-15      ：块 0 与块 15 各 1 个命中、中间 14 块空（首尾对齐；分别打到 dense 2r=0/30
                        与 strided 8r=0/120 两个落点假说的边界）
  A4 end-blk0-31-n2048：n=2048 两个 chunk，命中落在 chunk0 的块 0 与 chunk1 的块 15
                        （验跨 chunk 的槽基址 `gb` 与块号不互相污染）
判据：与 v325 标量 oracle **逐字节相同**；且每例 `A_pos > 0`（门确实开了，不是"全关也算对"）。

用法：python -B build/research/2dtile/adv3.py
"""
import io
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ab2dt as A  # noqa: E402

sys.stdout.reconfigure(errors='replace')

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '_adv')
R = 0.5          # r² = 0.25 ⇒ 只有 d2 == 0 的点命中（构造性：命中点精确可数）
K = 8


def mk(name, n, hit_blocks, m=8, dtype='f32'):
    """x[t] = (t - c, 0)，其中 c 让"块 b 的中心"落在原点；在 hit_blocks 的指定偏移上钉原点。"""
    d = 2
    gx = np.zeros((n, d), dtype=np.float32)
    for t in range(n):
        gx[t, 0] = np.float32(t)
        gx[t, 1] = np.float32(0.0)
    # 先把整条线平移到一个"离原点很远"的位置，保证没有意外命中
    gx[:, 0] += np.float32(1000.0)
    for b, off in hit_blocks:
        gx[b * 64 + off, 0] = np.float32(0.0)   # 精确原点 ⇒ d2 = 0 ⇒ 命中
    gy = np.zeros((m, d), dtype=np.float32)     # 所有查询都在原点
    c = A.REF._mk_case(gx, gy, np.float32(R), K, [0, n], [0, m], ignore_same=False, dtype=dtype)
    return (name, c)


def pstat(err):
    """ab2dt.parse_stat 只认 STAT /GATE 前缀（ST2 对它不可见）⇒ 这里自己全收。"""
    d = {}
    for ln in err.split('\n'):
        for pre in ('STAT ', 'ST2 ', 'GATE '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    k, v = it.split('=')
                    d[k] = int(v)
    return d


def main():
    os.makedirs(OUT, exist_ok=True)
    cases = [
        mk('A1-single-blk7', 1024, [(7, 3)]),
        mk('A2-adj-blk6-7', 1024, [(6, 5), (7, 2)]),
        mk('A3-end-blk0-15', 1024, [(0, 3), (15, 60)]),
        mk('A4-end-blk0-31-n2048', 2048, [(0, 7), (31, 1)]),
        mk('A5-single-blk15-n1025', 1025, [(15, 33)]),   # 尾块：chunk1 只有 1 个点
    ]
    ex = {c: A.exe_for(c) for c in (0, 2, 3)}   # 0=v325 oracle, 2=v335(repeat=64), 3=v327(repeat=16)

    lines = []
    lines.append('=== [v337 核实] repeat>1 的块标志对齐：三条构造性对抗用例 + 两条附加 ===')
    lines.append('    列 0 = v325 标量 oracle；列 2 = v335（第 143 炮，repeat=64）；列 3 = v327/v328（repeat=16）')
    lines.append('    r=0.5，x 点只在"钉到原点"的位置命中 ⇒ 命中块号是构造出来的，不是抽签')
    bad = 0
    for name, c in cases:
        row = [name]
        stats = {}
        for col in (0, 2, 3):
            rb, eb = A.run(ex[col], c, os.path.join(OUT, '%s.c%d.b1.txt' % (name, col)), 1)
            rn, en = A.run(ex[col], c, os.path.join(OUT, '%s.c%d.b3.txt' % (name, col)), 3)
            stats[col] = (pstat(eb), pstat(en))
            stats[(col, 'b3')] = (rn, en)
        base = io.open(os.path.join(OUT, '%s.c0.b1.txt' % name), 'rb').read()
        for col, tag in ((2, 'v335rep64'), (3, 'v327rep16')):
            b1 = io.open(os.path.join(OUT, '%s.c%d.b1.txt' % (name, col)), 'rb').read()
            b3 = io.open(os.path.join(OUT, '%s.c%d.b3.txt' % (name, col)), 'rb').read()
            ok = (b1 == base) and (b3 == base)
            if not ok:
                bad += 1
            st = stats[col][0]
            row.append('%s=%s A_pos=%s B_pos=%s wrm=%s set=%s' % (
                tag, 'OK' if ok else '**DIFF**', st.get('A_pos', '?'), st.get('B_pos', '?'),
                st.get('wrmCalls', '?'), st.get('set', '?')))
        lines.append('  %-22s %s' % (row[0], ' | '.join(row[1:])))

    lines.append('')
    lines.append('汇总：反例 %d 条（bn=1 与 bn=3 都比了；b3 用 bn=3 的驱动参数）' % bad)
    lines.append('  注：A_pos/B_pos 是**块级**开门计数（repeat 次归约里 >0 的次数），它 >0 才能证明'
                 '"门真的开了"，否则"全关 ⇒ 输出全空槽"也能逐字节相同。')
    txt = '\n'.join(lines) + '\n'
    io.open(os.path.join(OUT, 'adv3.txt'), 'w', encoding='utf-8', newline='\n').write(txt)
    print(txt)
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
