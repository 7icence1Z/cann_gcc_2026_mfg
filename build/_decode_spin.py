"""v319 计时尺子的解码器：把 8 个耗时增量解成「每个用例命中了哪几个形状门」。

用法：
    python -B build/_decode_spin.py 60.162 16.757 4522.060 135704.802 105598.611 3426.017 80.523 36.291 \
        --new <8 个新耗时，按用例 1..8>

原理（见 ops/radius/v319-spinmeter/NOTES.md §5/§6）：
    t_c(v319) - t_c(v318) = u * w_c，其中 u = 一个权重单位的时间，w_c = 该用例命中的门位之和（整数 1..127）。
    w_c 的二进制位就是形状普查表：
        bit0 = 载波（恒真）            bit1 = k >= 64
        bit2 = x 是 fp16               bit3 = d >= 3（三维坐标）
        bit4 = 单批(bx=by=1) 且 m*k != 2400
        bit5 = n >= 131072             bit6 = 单批且 m*k == 2400（= 用例 1 的已知签名，自检位）

判决口径（预登记 P1–P4 见 NOTES §5）：
    P1 = 用例 1 明显跳起且还有别的用例跳   → 解门位
    P2 = 8 个耗时与基线逐位相同           → 循环被删掉，尺子无效
    P3 = 只有用例 1 跳                    → spin 没传到 kernel
    P4 = 任何 precision 掉 / 耗时反而变短 → 保活写撞上了，废掉本设计
"""
import sys

BASE = [60.162, 16.757, 4522.060, 135704.802, 105598.611, 3426.017, 80.523, 36.291]

BIT_NAME = {
    0: 'carrier(恒真)',
    1: 'k>=64',
    2: 'fp16',
    3: 'd>=3',
    4: '单批∧m*k!=2400',
    5: 'n>=131072',
    6: '单批∧m*k==2400 (TP1 签名)',
}


def load():
    a = sys.argv[1:]
    if '--new' in a:
        i = a.index('--new')
        new = [float(x) for x in a[i + 1:i + 9]]
        a = a[:i] + a[i + 9:]
    else:
        new = None
    base = [float(x) for x in a[:8]] if len([x for x in a if not x.startswith('--')]) >= 8 else BASE
    return base, new


def solve(deltas, base, usable):
    """枚举 u 的候选（由用例 1 的 w 反解），取「所有可读用例都整成奇数权重（1..127）」的那个 u。

    约束来自设计本身：bit0 载波恒真 ⇒ 每个用例的 `w` 必为**奇数且 ≥1**（不存在 w=0 的用例；
    除非该用例连 1 个权重的增量都读不出来 —— 那是"不可读"，由 `usable` 排除，不是"未命中"）。
    """
    best = None
    for w1 in range(1, 128, 2):
        u = deltas[0] / w1
        if u <= 0:
            continue
        ws, err, ok = [], 0.0, True
        for c, d in enumerate(deltas):
            w = d / u
            r = round(w)
            if r < 1 or r > 127 or (r % 2 == 0):
                if usable[c]:
                    ok = False
                    break
            err += abs(w - r)
            ws.append(r)
        if not ok:
            continue
        cand = (err / 8.0, u, ws)
        if best is None or cand[0] < best[0]:
            best = cand
    return best


def main():
    base, new = load()
    if new is None:
        print('用法: python -B build/_decode_spin.py --new <8 个新耗时>')
        return 2
    deltas = [n - b for n, b in zip(new, base)]
    print('%-4s %12s %12s %12s %8s' % ('用例', 'base(µs)', 'new(µs)', 'Δ(µs)', 'Δ/base'))
    for c in range(8):
        print('%-4d %12.3f %12.3f %12.3f %7.1f%%'
              % (c + 1, base[c], new[c], deltas[c], 100.0 * deltas[c] / base[c]))
    tiny = all(abs(d) < max(1.0, 0.01 * base[c]) for c, d in enumerate(deltas))
    if tiny:
        print('\n⇒ P2：8 个耗时与基线同量级 ⇒ 循环被删掉/未执行，尺子无效。')
        return 1
    if all(deltas[c] < max(1.0, 0.01 * base[c]) for c in range(1, 8)):
        print('\n⇒ P3：只有用例 1 跳 ⇒ spin 没传到 kernel 或 mask 错。')
        return 1
    best = solve(deltas, base)
    if best is None:
        print('\n⇒ 无解：增量不能同时整成 1..127 的权重 ⇒ 有别的耗时代价混进来了。')
        return 1
    err, u, ws = best
    print('\n单位时间 u = %.3f µs / 权重    平均拟合误差 = %.3f 权重' % (u, err))
    print('\n%-4s %6s %-10s %s' % ('用例', '权重', '二进制', '门位（1 = 命中）'))
    for c in range(8):
        bits = [BIT_NAME[b] for b in range(7) if ws[c] >> b & 1]
        print('%-4d %6d %-10s %s' % (c + 1, ws[c], bin(ws[c])[2:].zfill(7), ' · '.join(bits) or '—'))
    print('\n普查表（Y = 命中）：')
    hdr = '| 用例 | ' + ' | '.join('bit%d' % b for b in range(7)) + ' |'
    print(hdr)
    print('|' + '---|' * 8)
    for c in range(8):
        print('| %d | ' % (c + 1) + ' | '.join('Y' if ws[c] >> b & 1 else '.' for b in range(7)) + ' |')
    print('\n门位含义：' + '；'.join('bit%d=%s' % (b, BIT_NAME[b]) for b in range(7)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
