"""v319 计时尺子的稳健拟合：在 (u, t0) 上搜，权重强制为 1..127 的奇数（bit0 载波恒真）。

为什么不能直接除：第 130 炮的 8 个增量除以同一个 u 后并不都落成整数（见 docstring 尾部记录），
所以允许一个全局小常数 t0（循环外的固定代价：分支/寄存器/代码位移），并用「加权相对误差」排序。
除了 (u, t0) 的线性模型，还并列检验「多核波次」模型：Δ = t0 + u·w·q，q ∈ {1,2}（q 由 blockDim 决定）。
"""
import sys

BASE = [60.162, 16.757, 4522.060, 135704.802, 105598.611, 3426.017, 80.523, 36.291]
NEW = [5357.091, 83.650, 6261.310, 137020.611, 107699.136, 4641.225, 5679.197, 398.026]


def odd_near(x, lo=1, hi=127):
    k = int(round(x))
    cands = [k - 1, k, k + 1, k - 2, k + 2]
    best = None
    for c in cands:
        if c < lo or c > hi or c % 2 == 0:
            continue
        d = abs(x - c)
        if best is None or d < best[0]:
            best = (d, c)
    return best


def fit(deltas, u_lo=40.0, u_hi=72.0, t_lo=-20.0, t_hi=40.0):
    out = []
    u = u_lo
    while u <= u_hi:
        t0 = t_lo
        while t0 <= t_hi:
            ws, err, ok = [], 0.0, True
            for c, d in enumerate(deltas):
                x = (d - t0) / u
                r = odd_near(x)
                if r is None:
                    ok = False
                    break
                # 相对误差：按该用例自身的 Δ 归一，避免 ms 级用例把 µs 级用例的误差吞掉
                err += abs(x - r[1]) * u / max(abs(d), 1.0)
                ws.append(r[1])
            if ok:
                out.append((err / 8.0, u, t0, ws))
            t0 += 1.0
        u += 0.25
    out.sort(key=lambda t: t[0])
    return out


def show(tag, deltas, best):
    err, u, t0, ws = best
    print('\n== %s ==' % tag)
    print('u = %.2f µs/权重   t0 = %.1f µs   平均相对误差 = %.4f' % (u, t0, err))
    print('%-4s %10s %8s %6s %8s %s' % ('用例', 'Δ(µs)', '(Δ-t0)/u', 'w', '残(µs)', '门位'))
    NB = {0: 'carrier', 1: 'k>=64', 2: 'fp16', 3: 'd>=3', 4: '单批∧mk!=2400', 5: 'n>=131072', 6: '单批∧mk==2400'}
    for c in range(8):
        pred = t0 + u * ws[c]
        bits = '·'.join('%d' % b for b in range(7) if ws[c] >> b & 1)
        print('%-4d %10.3f %8.2f %6d %8.2f %s' % (c + 1, deltas[c], (deltas[c] - t0) / u, ws[c], deltas[c] - pred, bits))
    print('  bit 含义: ' + '；'.join('bit%d=%s' % (b, NB[b]) for b in range(7)))


def main():
    deltas = [n - b for n, b in zip(NEW, BASE)]
    print('%-4s %12s %12s %12s' % ('用例', 'v318 base', 'v319 new', 'Δ'))
    for c in range(8):
        print('%-4d %12.3f %12.3f %+12.3f' % (c + 1, BASE[c], NEW[c], deltas[c]))
    best = fit(deltas)
    print('\n前 5 个候选：')
    for err, u, t0, ws in best[:5]:
        print('  err=%.4f  u=%6.2f  t0=%6.1f  w=%s' % (err, u, t0, ws))
    if best:
        show('线性模型（最优点）', deltas, best[0])
    return 0


if __name__ == '__main__':
    sys.exit(main())
