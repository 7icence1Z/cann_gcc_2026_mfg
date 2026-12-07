# -*- coding: utf-8 -*-
"""c4row/calc.py —— 四步计分与三世界敏感度（本脚本只打印，不改任何既有文件）。

四步（AGENTS §0.7-9(b)）：比值 -> ÷ln1.5(=0.405465) -> +1 -> 100÷
基准：c4 = 416.983 µs（`v2474-t4tab` 判题读数），tbest = 80.106 µs ⇒ 单格 19.73 分。
预算：3957 cycle/查询（416.983 × 1.803 GHz ÷ 189.6 查询/核）。
"""
import math

TB = 80.106
L15 = math.log(1.5)
T0 = 416.983
BUD = 3957.0
B2 = 1317.0          # 行写回桶（c4dense report 桶 2）


def score(t):
    return 100.0 / (1.0 + math.log(t / TB) / L15)


def four(t):
    r = t / TB
    a = math.log(r) / L15
    return r, a, 100.0 / (1.0 + a)


def sens(p, dma_new, dma_old=190.0):
    """行写回 DMA 次数 dma_old -> dma_new 时 c4 的预测 µs（只把桶 2 按次数摊薄）。"""
    cut = p * (1.0 - dma_new / dma_old)
    return (BUD - cut) / BUD * T0, cut


def main():
    print('== 基准 ==')
    r, a, s = four(T0)
    print('  t=%.3f  ratio=%.4f  ln/ln1.5=%.4f  score=%.3f' % (T0, r, a, s))
    s0 = s
    print('== 反解：均分增益 -> 需要的 c4 µs ==')
    for gain in (0.25, 0.5, 0.95, 1.0):
        # 八格等权 => 单格增益 = 8 * gain
        need = s0 + 8.0 * gain
        # 100/(1+a) = need  =>  a = 100/need - 1 ; t = TB * 1.5**a
        aa = 100.0 / need - 1.0
        t = TB * (1.5 ** aa)
        print('  +%.2f 均分 => 单格 %.2f 分 => a=%.4f => t=%.1f µs (%.3f×)'
              % (gain, need, aa, t, t / TB))
    print('== 任务书三档复算 ==')
    for t in (416.983, 400.0, 373.0, 350.0, 322.0, 309.0, 297.0, 290.0, 287.0, 281.0, 235.0):
        r, a, s = four(t)
        print('  t=%7.2f  ratio=%.4f  单格=%6.2f  均分增益=%+.3f'
              % (t, r, s, (s - s0) / 8.0))
    print('== 三世界敏感度（A = 190/DMA_new）==')
    for p in (1317.0, 1000.0, 300.0):
        for dma in (12.0, 16.0, 25.0, 42.0, 70.0, 130.0):
            t, cut = sens(p, dma)
            r, a, s = four(t)
            print('  P=%4.0f  DMA/核=%3.0f  A=%5.2f  省 %6.1f cycle/查询  t=%6.1f µs  '
                  '单格=%5.2f  均分=%+.3f'
                  % (p, dma, 190.0 / dma, cut, t, s, (s - s0) / 8.0))
        print()


if __name__ == '__main__':
    main()
