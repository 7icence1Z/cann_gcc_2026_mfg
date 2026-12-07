# -*- coding: utf-8 -*-
"""第 11 轮：直接回答「还是没有能翻倍的提速？」—— 把 `Exact` 拆成「链」与「尾」，算四条组合。

`Exact` 的机身（c4，al=504，1581 cycle/查询）按源码拆三段：
  A 串行尾   L1603–1609：每命中一次 UB 读 `ids.GetValue(j)`（7.4 cycle）+ 2 次 GM 标量存
  B 向量链   L1537–1547：DD=2 共 5 条算术 + CompareScalar + GatherMask = 7 条
  C 屏障     L1538–1549：6 道 PIPE_V（≈1.04）+ 2 道 PIPE_ALL
硬事实：c4 `h = 36.86 < k = 64` ⇒ L1555 的快路径 `(int)nh >= (int)a.k` **永不成立** ⇒ 每查询必走串行尾。
GM 标量**存**是投递式的（`AGENTS §0.7` 更正：判题机逐命中 2 次标量存只值 39.3 cycle/查询）
⇒ 尾的本体是那 `h` 次 UB 读，不是存。
"""
import math

F_CLK, T0, LN15 = 1803.0, 3.547, math.log(1.5)
TB = {'c4': 85.356, 'c5': 67.390}
US = {'c4': 584.988, 'c5': 266.638}
B = {'c4': 40.0, 'c5': 40.0}
M = {'c4': 25757.0, 'c5': 5100.0}
AL = {'c4': 504.0, 'c5': 1610.0}
RG = {'c4': 46.5, 'c5': 233.0}
H = {'c4': 36.86, 'c5': 37.0}      # h = 每查询命中数（c4 有实测 36.86；c5 用同量级）
UB_RD = 7.4                        # UB 标量读（radius.cpp L1560 的 v867 注释，本仓唯一真机出处）
V_BAR = 1.04                       # 一道 PIPE_V（FACTS §24 律 1）
ALL_BAR = 1.04                     # PIPE_ALL 的溢出部分未知；只记条数，不擅定价
NOPS = 7.0


def sc(us, tb):
    return 100.0 if us <= tb else 100.0 / (1.0 + math.log(us / tb) / LN15)


body = {c: (US[c] - T0) * F_CLK / (M[c] / B[c]) for c in TB}
ex = {c: body[c] - RG[c] for c in TB}
cur = {c: sc(US[c], TB[c]) for c in TB}
o = []
P = o.append

# 尾：h 次 UB 读 + 4 次标量读（count/rows/ys×2）+ 1 次 counts 写
tail = {c: H[c] * UB_RD + 5 * UB_RD for c in TB}
# 屏障
barr = {c: (3 * 2 + 1) * V_BAR + 2 * ALL_BAR for c in TB}   # DD=2 共 6+1 道 PIPE_V
chain = {c: ex[c] - tail[c] - barr[c] for c in TB}
popop = {c: chain[c] / NOPS for c in TB}

P('=' * 104)
P('[r11] 「翻倍」这件事：`Exact` 的三段拆解 + 四条组合')
P('=' * 104)
P('')
P('-- 1. `Exact` 三段（源码逐行定价）--')
P('   %-4s %10s %10s %8s %12s %8s %12s' % ('格', 'Exact/q', 'A 串行尾', 'B 屏障', 'C 向量链', '链占比', '链 cyc/op'))
for c in ('c4', 'c5'):
    P('   %-4s %10.1f %10.1f %8.1f %12.1f %7.1f%% %12.1f'
      % (c, ex[c], tail[c], barr[c], chain[c], 100.0 * chain[c] / ex[c], popop[c]))
P('')
P('   ⇒ 尾 = `h × 7.4 + 5 × 7.4`：c4 `%.0f × 7.4 + 37 = %.0f`（`h = 36.86`）。' % (H['c4'], tail['c4']))
P('   ⇒ **c4 `h = 36.86 < k = 64` ⇒ L1555 快路径 `(int)nh >= (int)a.k` 永不成立 ⇒ 每查询必走串行尾。**')
P('   ⇒ 链 `%.0f cycle/op`，而稠密律在 `al=504` 给 `%.1f` ⇒ 链本身是 %.1f 倍的稠密价。'
  % (popop['c4'], 0.156 * 504, popop['c4'] / (0.156 * 504)))
P('')

P('-- 2. 四条路各自值多少（c4）--')
P('   `T` 摊宽只摊**链**（尾与写回是逐查询的，摊不掉）；`T` 的真界是 `4096//al`。')
P('')
P('   %-26s %10s %10s %10s %8s %10s %10s' % ('做法', '尾', '链', '机身', 'µs', '分', 'Δ均分'))
rows = []


def run(lab, t, kill_tail):
    for c in ('c4',):
        tl = 0.0 if kill_tail else tail[c]
        ch = chain[c] + barr[c]
        e = ch / t + tl
        bd = e + RG[c]
        us = bd * (M[c] / B[c]) / F_CLK + T0
        s = sc(us, TB[c])
        rows.append((lab, t, kill_tail, c, e, bd, us, s, (s - cur[c]) / 8.0))
        P('   %-26s %10.0f %10.0f %10.0f %8.1f %10.2f %+10.2f'
          % (lab, tl, ch / t, bd, us, s, (s - cur[c]) / 8.0))


run('现状', 1, False)
run('只把尾改成 DMA 写', 1, True)
run('只 `T=4` 摊链', 4, False)
run('只 `T=8` 摊链', 8, False)
run('`T=4` 摊链 + DMA 写', 4, True)
run('`T=8` 摊链 + DMA 写', 8, True)
P('')
P('   ⇒ **任一条单独都不到「翻倍」**：')
P('     · 只改尾 ⇒ `%+.2f` 均分（单格 `%+.1f`）' % (rows[1][8], rows[1][7] - cur['c4']))
P('     · 只 `T=4` ⇒ `%+.2f` 均分（单格 `%+.1f`）' % (rows[2][8], rows[2][7] - cur['c4']))
P('     · 只 `T=8` ⇒ `%+.2f` 均分（单格 `%+.1f`）' % (rows[3][8], rows[3][7] - cur['c4']))
P('   ⇒ **两条一起才翻倍量级**：')
P('     · `T=4` + DMA 写 ⇒ `%+.2f` 均分（单格 `%+.1f`，`%.0f → %.0f µs`）'
  % (rows[4][8], rows[4][7] - cur['c4'], US['c4'], rows[4][6]))
P('     · `T=8` + DMA 写 ⇒ `%+.2f` 均分（单格 `%+.1f`，`%.0f → %.0f µs`）**低于 `tbest` ⇒ 100 分**'
  % (rows[5][8], rows[5][7] - cur['c4'], US['c4'], rows[5][6]))
P('')

P('-- 3. 为什么两条独立的记录都是负的 --')
P('   `v838`（已判 **+8.4 µs**，c4 `667.473`）：它「移走了标量工作，但把两次逐查询 `DataCopyPad` 与同步')
P('   `WaitFlag<MTE3_V>` 原样留着」⇒ **只做「尾」这一半，却把 DMA 的价原样加回来。**')
P('   `v1370-us4qt`（已判 **−1.501**）：它只装 `T`，但①装在 grid 臂（那里算术本来 `≈0`）②只摊 7 条里的 3 条')
P('   ③用 `2028` 当 lane 上限（真界 `4096//al`）。')
P('   ⇒ **两条记录各只覆盖了一条腿的一半，所以都测出了「税」。**')
P('')

P('-- 4. 直接回答「还是没有能翻倍的提速？」--')
P('   **有，而且现在能把数写全。** c4 走 `585 → %.0f µs`（`%.1f 倍`）需要三件事同时在场：'
  % (rows[5][6], US['c4'] / rows[5][6]))
P('     ① 链按 `T = 4096//al = 8` 摊宽（不是项目里的 4）；')
P('     ② 写回从逐命中标量循环改成 UB 内填 `-1` + 宽 `DataCopyPad`；')
P('     ③ `DataCopyPad` 的 `SetFlag/WaitFlag<MTE3_V>` 按 `T` 摊掉（`v838` 就死在这一步）。')
P('   任一缺席：① 单独 `%+.2f`、② 单独 `%+.2f`、②+③ 单独 = `v838` 的 `−%.0f µs`。' % (rows[2][8], rows[1][8], 667.473 - US['c4']))
P('')
P('   ⚠️ 全部建立在两个未测的前提上，必须明写：')
P('     · **`T` 摊宽能让链的单价不掉**（= 第 10 轮的世界 A）。若单价随 lane 涨，① 变负；')
P('     · **`PIPE_ALL` 的真实价未知**，这里只记 1.04/道；若它远比这个贵，链的占比会下降，两条腿的账都要重算。')
P('   ⇒ 所以第一炮只能测①（`T=4`），拿到读数后再决定②。')

open('build/cb01/root/r11_out.txt', 'w', encoding='utf-8', newline='\n').write('\n'.join(o) + '\n')
print('\n'.join(o))
