# -*- coding: utf-8 -*-
"""第 148 炮三种兑现档位的先验结算（不许事后拿读数反推目标）。"""
import math, sys
sys.stdout.reconfigure(encoding='utf-8')

TB = [7.087, 5.350, 53.861, 493.743, 205.281, 145.173, 7.107, 5.177]
BASE = [46.247, 17.203, 2042.967, 12646.850, 10340.127, 9675.800, 56.607, 13.537]

def sc(t, tb):
    r = t / tb
    if r <= 1.0:
        return 100.0
    return 100.0 / (1.0 + math.log(r) / math.log(1.5))

def mean(ts):
    return sum(sc(t, tb) for t, tb in zip(ts, TB)) / 8.0

# ALU 地板（衍生，来自 BUILD_TAX/FLOOR 的成本模型）：c4 450、c5 197；c6 无独立地板 ⇒ 按 c4 同比例外推
FLOOR4, FLOOR5 = 450.0, 197.0

def mk(c3, c4, c5, c6):
    return [BASE[0], BASE[1], c3, c4, c5, c6, BASE[6], BASE[7]]

SCEN = [
    ("A 全额兑现（地板+10%）", mk(120.0, FLOOR4 * 1.10, FLOOR5 * 1.12, 160.0)),
    ("B 半兑现（各约 1 ms 级）", mk(600.0, 1000.0, 900.0, 800.0)),
    ("C 跑通不变快（仍 9–13 ms）", mk(2042.967, 12646.850, 10340.127, 9675.800)),
    ("D 只 c4/c5 兑现、c6 退回 3762.776", mk(2042.967, FLOOR4 * 1.10, FLOOR5 * 1.12, 3762.776)),
]

mb = mean(BASE)
print('第 144 炮基线（衍生均分） = %.2f' % mb)
print('=' * 96)
hdr = '%-26s' % '档位'
for i in range(1, 9):
    hdr += '%9s' % ('c%d' % i)
hdr += '%9s' % '均分'
print(hdr)
print('%-26s' % '第 144 炮 µs' + ''.join('%9.1f' % v for v in BASE) + '%9.2f' % mb)
print('-' * 96)
for name, ts in SCEN:
    row = '%-26s' % name
    for t, tb in zip(ts, TB):
        row += '%8.2fx' % (t / tb)
    row += '%9.2f  (Δ%+.2f)' % (mean(ts), mean(ts) - mb)
    print(row)
print('=' * 96)
print('逐格 t/tbest 基线: ' + ' '.join('c%d=%.2fx' % (i + 1, BASE[i] / TB[i]) for i in range(8)))
for name, ts in SCEN:
    print('%-26s' % name + ' '.join('c%d=%.2fx' % (i + 1, ts[i] / TB[i]) for i in range(8)))
