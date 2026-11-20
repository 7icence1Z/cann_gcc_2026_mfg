"""v320 标定炮的解码器：用两发耗时差把第 130 炮的权重表**过定**解出来。

输入：第 130 炮（v319，`spin = s`）与第 131 炮（v320，`spin = s | 128`）各自的 8 个耗时（µs）。
模型：Δ_c = t0 + u·s_c（第 130 炮，`Δ = t319 - t318`）；
      第 131 炮同一条代码路径、只多一个常数 ⇒ Δ'_c = t0 + u·(s_c + 128) ⇒ **Δ'_c - Δ_c = 128u**。

求解（全部是封闭式，不搜网格）：
  1. `D_c = (t320_c - t319_c)` 对 8 个用例都应等于 `128u` ⇒ `u = mean(D)/128`，极差给出模型自检；
  2. `s₂ = 1`（第 130 炮已证用例 2 只有载波）⇒ `t0 = Δ₂ - u`；
  3. `s_c = round((Δ_c - t0)/u)`，逐用例残差 `|Δ_c - t0 - u·s_c|` 给出拟合质量；
  4. `s_c` 拆二进制 = 形状普查；结构校验：`s` 必为奇数、`bit4 ⊕ bit6`。

用法：
    python -B build/_spin_cal.py --t319 5357.091 83.650 ... --t320 11000 5000 ...
    python -B build/_spin_cal.py --selftest          # 合成数据自检
"""
import sys

BASE318 = [60.162, 16.757, 4522.060, 135704.802, 105598.611, 3426.017, 80.523, 36.291]
NB = {0: 'carrier', 1: 'k>=64', 2: 'fp16', 3: 'd>=3', 4: '单批∧m*k!=2400', 5: 'n>=131072', 6: '单批∧m*k==2400'}


def parse(argv):
    if '--selftest' in argv:
        # 合成：u = 48.5，t0 = 18，s = [109,1,35,27,43,25,115,7] —— 但 115 违反互斥，故用合法表
        s = [109, 1, 35, 27, 43, 25, 111, 7]
        u, t0 = 48.5, 18.0
        t319 = [b + t0 + u * w for b, w in zip(BASE318, s)]
        t320 = [x + 128 * u for x in t319]
        return [round(x, 3) for x in t319], [round(x, 3) for x in t320], s
    t319 = t320 = None
    if '--t319' in argv:
        i = argv.index('--t319')
        t319 = [float(x) for x in argv[i + 1:i + 9]]
    if '--t320' in argv:
        i = argv.index('--t320')
        t320 = [float(x) for x in argv[i + 1:i + 9]]
    return t319, t320, None


def main():
    t319, t320, truth = parse(sys.argv[1:])
    if not t319 or not t320:
        print(__doc__)
        return 2
    d130 = [t319[c] - BASE318[c] for c in range(8)]
    D = [t320[c] - t319[c] for c in range(8)]
    print('%-4s %12s %12s %12s %12s %12s' % ('用例', 't319(µs)', 't320(µs)', 'Δ130(µs)', 'D=t320-t319', 'D/128'))
    for c in range(8):
        print('%-4d %12.3f %12.3f %12.3f %12.3f %12.3f' % (c + 1, t319[c], t320[c], d130[c], D[c], D[c] / 128))
    mean_D = sum(D) / 8.0
    spread = max(D) - min(D)
    u = mean_D / 128.0
    print('\n① 自检：8 个 D 的均值 = %.3f µs，极差 = %.3f µs（%.2f%%）⇒ u = %.4f µs/权重'
          % (mean_D, spread, 100.0 * spread / mean_D, u))
    if spread / mean_D > 0.02:
        print('   ⚠️ 极差 > 2%% ⇒ 线性模型或 t0 不变量假设有问题，下面的 s 仅供参考')
    t0 = d130[1] - u          # 用例 2 只有载波
    print('② t0 = Δ130₂ − u = %.3f µs' % t0)
    print('\n③ 权重与残差')
    print('%-4s %12s %8s %6s %10s %s' % ('用例', 'Δ130(µs)', '(Δ-t0)/u', 's', '残(µs)', '门位'))
    bad = 0
    s_tab = []
    for c in range(8):
        x = (d130[c] - t0) / u
        s = int(round(x))
        s_tab.append(s)
        resid = d130[c] - t0 - u * s
        bits = ' · '.join(NB[b] for b in range(7) if s >> b & 1) or '（无）'
        flag = ''
        if s % 2 == 0:
            flag += ' [✗ 应为奇数]'
            bad += 1
        if (s >> 4 & 1) and (s >> 6 & 1):
            flag += ' [✗ bit4∧bit6 互斥]'
            bad += 1
        print('%-4d %12.3f %8.2f %6d %10.2f %s%s' % (c + 1, d130[c], x, s, resid, bits, flag))
    print('\n普查表（Y = 命中，. = 未命中）')
    print('| 用例 | ' + ' | '.join('bit%d' % b for b in range(7)) + ' |')
    print('|' + '---|' * 8)
    for c in range(8):
        print('| %d | ' % (c + 1) + ' | '.join('Y' if s_tab[c] >> b & 1 else '.' for b in range(7)) + ' |')
    print('\n门位含义：' + '；'.join('bit%d=%s' % (b, NB[b]) for b in range(7)))
    if truth is not None:
        ok = s_tab == truth
        print('\n[selftest] 合成真值 s = %s ⇒ %s' % (truth, 'PASS 解对' if ok else 'FAIL 解错: %s' % s_tab))
        return 0 if ok else 1
    if bad:
        print('\n⚠️ 有 %d 条结构校验失败 ⇒ 把 u/t0 当作待复核量，别直接采信' % bad)
    return 0


if __name__ == '__main__':
    sys.exit(main())
