# -*- coding: utf-8 -*-
"""输出写回的分核归属：谁写了哪条 64 B 缓存行 / 哪个 32 B 扇区。

问题来源：v218 的分核公式是「查询数均分」
    q0 = m*bid/bn,  q1 = m*(bid+1)/bn     (ops/radius/v218-wrapscan/op_kernel/radius.cpp:309)
槽位 = 行内下标 s = i*k + c（row1 区从 s = m*k 开始），输出基址 64 B 对齐。

真机写粒度 32 B = 4 个 int64。若相邻两核的槽区间落在**同一个 32 B 扇区**，
按 32 B 粒度落盘时后写者会整扇区覆盖先写者 ⇒ 那半个扇区的槽全废（读回来是邻居的值）。

本脚本：
  ① 核对构造 A（m=40, k=4, S=160）在 bn = 1 / 20 / 40 下的行与扇区归属；
  ② 在 E ∈ {160,320,480,640}（E 是 160 的整数倍）与 bn ∈ 1..64 上穷举，
     看有没有哪个组合让扇区跨核**恰好废掉 0.15E 个槽**（锚点尺的 24 槽）。
"""
SECTOR_I64 = 4          # 32 B / 8 B
LINE_I64 = 8            # 64 B / 8 B


def owners(m, k, bn):
    S = m * k
    who = [-1] * (2 * S)
    for b in range(bn):
        for i in range(m * b // bn, m * (b + 1) // bn):
            for c in range(k):
                who[i * k + c] = b
                who[S + i * k + c] = b
    return who, S


def units(m, k, bn, per):
    """把输出按 per 个 int64 一组切开，返回 [(起始槽, 写者集合, 各槽写者)]。"""
    who, S = owners(m, k, bn)
    out = []
    for start in range(0, 2 * S, per):
        w = who[start:start + per]
        out.append((start, sorted(set(x for x in w if x >= 0)), w))
    return out, S


def clobber_dead(m, k, bn, per=SECTOR_I64):
    """32 B 粒度落盘时，同一扇区内被后写者覆盖掉的槽数（每扇区最多 per-1 个）。"""
    dead = 0
    u, _ = units(m, k, bn, per)
    for _start, ws, w in u:
        ws2 = [x for x in w if x >= 0]
        if len(set(ws2)) > 1:
            last = ws2[-1]
            dead += sum(1 for x in ws2 if x != last)
    return dead


def part1():
    m, k = 40, 4
    S = m * k
    print('=== ① 构造 A（m=40, k=4, S=%d 槽；输出 %d 个 int64 = %d B = %d 条 64 B 行）==='
          % (S, 2 * S, 16 * S, 2 * S // LINE_I64))
    for bn in (1, 20, 40):
        L, _ = units(m, k, bn, LINE_I64)
        sec, _ = units(m, k, bn, SECTOR_I64)
        sh_line = sum(1 for x in L if len(x[1]) > 1)
        sh_sec = sum(1 for x in sec if len(x[1]) > 1)
        print('  bn=%-2d  64 B 行 %d 条（多核共享 %d）；32 B 扇区 %d 个（多核共享 %d）；'
              '32 B 粒度预计废槽 %d'
              % (bn, len(L), sh_line, len(sec), sh_sec, clobber_dead(m, k, bn)))
    print('  结论：bn=1 与 bn=20 每核独占整行/整扇区（零跨核）；bn=40 时每核写 4 槽 = 恰好一个对齐扇区，')
    print('        但一条 64 B 行装两个核（用户所述"40 条行全部由两核共享"成立）——**扇区级仍然独占**，')
    print('        所以构造 A 在 bn=40 下也不触发 32 B 覆盖。')


def part2():
    print()
    print('=== ② 穷举：是否存在 (E, k, bn) 让「32 B 扇区跨核」恰好废掉 0.15E 个槽 ===')
    hits = []
    for E in (160, 320, 480, 640):
        for k in (1, 2, 4, 8, 16, 32, 64):
            if E % k:
                continue
            m = E // k
            for bn in range(1, 65):
                dead = clobber_dead(m, k, bn)
                if dead and dead == round(0.15 * E):
                    hits.append((E, m, k, bn, dead))
    if hits:
        for E, m, k, bn, dead in hits:
            print('  命中  E=%d  m=%-5d k=%-2d bn=%-2d => 废 %d 槽 = 0.15E' % (E, m, k, bn, dead))
    else:
        print('  ⛔ 没有任何 (E, k, bn) 让扇区跨核恰好废掉 0.15E 个槽。')

    print()
    print('=== ③ 量级参考（E=160）：各 bn / k 的废槽数与占比（32 B 扇区模型）===')
    hdr = '  bn  ' + '  '.join('k=%-2d' % k for k in (4, 8, 16, 32))
    print(hdr)
    for bn in (1, 2, 4, 8, 10, 16, 20, 24, 32, 40, 48, 64):
        cells = []
        for k in (4, 8, 16, 32):
            m = 160 // k
            d = clobber_dead(m, k, bn)
            cells.append('%2d/%4.2f' % (d, d / 160.0))
        print('  %-4d ' % bn + '  '.join(cells))
    print('  （斜杠前 = 废槽数，斜杠后 = 废槽占 E 的比例；锚点尺读出的是 24 槽 / 0.15）')


if __name__ == '__main__':
    part1()
    part2()
