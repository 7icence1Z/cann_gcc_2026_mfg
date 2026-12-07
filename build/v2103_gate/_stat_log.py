# -*- coding: utf-8 -*-
"""从 _gate_full3.log 抽账：静态项、prefire、命中/回退统计、解锁清单。"""
import io
import re

P = 'build/v2103_gate/_gate_full3.log'
L = io.open(P, encoding='utf-16', errors='replace').read().split('\n')

keys = ['静态', 'prefire', 'PASS', 'FAIL', '用例', '命中', '回退', '小计', '合计', '结论',
        '解锁', '回归', '覆盖', '阈值', 'GATE']
for i, l in enumerate(L):
    s = l.rstrip()
    if not s:
        continue
    if any(k in s for k in keys):
        print('%4d: %s' % (i + 1, s[:160]))
