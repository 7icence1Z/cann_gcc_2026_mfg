#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把第 409 炮 v1011-prefix512 写进 build/shotlog.tsv。"""
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LOG = os.path.join(ROOT, 'build', 'shotlog.tsv')

TIME = '2026-11-25 20:35'
VARIANT = 'v1011-prefix512'
SID = '6b06d2d485ad43bbe0d8aa30'
CELLS = '9.680 / 7.353 / 75.016 / 595.827 / 262.920 / 436.477 / 9.990 / 8.037'
COL5 = '8 格合并写在 case1 列（本行无逐格两列分写）'
NOTE = (
    '[块前缀 512 + 每块"全查询收满即退出块循环"，内核 +861 B] 8/8 Pass prec=1，'
    '衍生均分 **31.57 < 在榜 33.59（-2.02）**，是一发干净的负结果。逐格 d_us：'
    'c1 +0.830(+9.4%) / c2 +0.113(+1.6%) / c3 +5.262 / c4 +10.839 / c5 -3.718 / '
    'c6 **+50.703(+13.1%)** / c7 +1.007(+11.2%) / c8 +0.740(+10.1%)。'
    '**不是窗口**：c2 是窗口计，只动 +1.6%（c2 噪声 ±0.18us ≈ ±2.5%），历史上坏窗口会让 c2 漂 +5~18%'
    '（v648→v663 +18%）⇒ 窗口中性偏好，而 c1/c7/c8 齐步 +9~11% 是真机制亏损。'
    '**关键结构发现**：内核只 +861 B（+0.64%），却让三个没碰到的格齐步 +10%；'
    '而 v1004 是 +8.4% 字节 ⇒ +5~14%。⇒ **体积税不是按字节线性，是"只要动了内核文本就重置 UB 布局/'
    '指令排布"的阶跃惩罚**（AGENTS 5-5 那条"新加一段代码、语句数逐位不变、真机慢 38us"的同一现象）。'
    '⇒ 对四格（占 35% 总分）任何内核改动都要先付 ~10% ≈ -3.2 均分的税。'
    '⇒ 从此优先"内核零字节"的包（纯 host），或净删除。'
    '**预登记判据触发**：c1=9.680 > 8.80 ⇒ 按 v1011 NOTES 4 节约定，「少扫点（块前缀/早退出）」'
    '与「空间索引」两族**当晚关闭**。另一条判据未触发（无格 < 3.55us ⇒ 3.547 空核地板仍然成立）。'
    '附带作废：c6 的 3.55 地板论不受影响；「NB 512 已经是 v940 既有形态」这一点由本发复述确认。'
)


def main():
    raw = io.open(LOG, 'rb').read()
    assert b'\r' not in raw, 'shotlog 含 CR'
    text = raw.decode('utf-8')
    lines = [ln for ln in text.split('\n') if ln.strip()]
    assert len(lines) == 409, '行数变了: %d' % len(lines)
    assert 'v1011-prefix512' not in text, '已经记过一次'
    for f in (TIME, VARIANT, SID, CELLS, COL5, NOTE):
        assert '\t' not in f and '\n' not in f, '字段里混了分隔符'
    row = '\t'.join([TIME, VARIANT, SID, CELLS, COL5, NOTE])
    new = text.rstrip('\n') + '\n' + row + '\n'
    with io.open(LOG, 'wb') as fh:
        fh.write(new.encode('utf-8'))
    print('appended. lines now = %d' % len([l for l in new.split('\n') if l.strip()]))
    print('CR = 0, bytes = %d' % len(new.encode('utf-8')))


if __name__ == '__main__':
    main()
