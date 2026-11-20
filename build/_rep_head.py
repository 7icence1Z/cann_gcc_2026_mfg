# -*- coding: utf-8 -*-
"""修报告抬头两处不准确：生成时间、以及"用例 1 全部 Pass"（第 18 炮是 WA，且是刻意的）。"""
import io

P = 'build/overnight/REPORT_1118_MORNING.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in t


def sub(old, new):
    global t
    assert t.count(old) == 1, (t.count(old), old[:50])
    t = t.replace(old, new)


sub('> 生成时间：2026-11-18 08:1x（第 18 炮的读数在 §2 表末逐条补记）',
    '> 生成时间：2026-11-18 09:0x（18 炮读数全部补齐，§2 表可直接引用）')
sub('> 一句话：**夜里发了 18 炮、间隔全部 ≥30 分钟、用例 1 全部 Pass、用例 2 一次也没到 `1.0`；',
    '> 一句话：**夜里发了 18 炮、间隔全部 ≥30 分钟、用例 1 前 17 炮全 Pass（第 18 炮是刻意改阈值的仪器，WA 属预期）、用例 2 一次也没到 `1.0`；')

with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t)
b = open(P, 'rb').read()
assert b.count(b'\r\n') == 0
print(P, '->', len(b), 'B')
