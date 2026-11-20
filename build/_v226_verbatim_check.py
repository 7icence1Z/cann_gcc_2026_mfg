# -*- coding: utf-8 -*-
"""核对 NOTES.md §3/§4 引用的"逐字"块是否真的与日志一致。

做法：把每条日志按行比对 —— 列出"日志里有、NOTES 里没有"的行（应当只有我刻意不引的头部行），
以及"NOTES 里以日志行开头但尾部空格不同"的行（行尾空白差异要如实报告）。
"""
import io
import os
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
os.chdir(ROOT)
notes = io.open('ops/radius/v226-pxbatch/NOTES.md', encoding='utf-8', newline='').read()
nlines = notes.split('\n')

LOGS = ['build/_v226_abc.log',
        'build/_v226_04_gate.log',
        'build/_v226_04_gate_rerun.log',
        'build/_v226_03_cell_diff_now.log',
        'build/_v226_03_cell_diff_rerun.log']

exact = set(nlines)
rstrip = {ln.rstrip() for ln in nlines}

for lg in LOGS:
    raw = io.open(lg, encoding='utf-8', newline='').read().split('\n')
    miss, space_only = [], []
    for ln in raw:
        if not ln.strip():
            continue
        if ln in exact:
            continue
        if ln.rstrip() in rstrip:
            space_only.append(ln)
        else:
            miss.append(ln)
    print('== %s  共 %d 行 ==' % (lg, len(raw) - 1))
    print('   逐字命中 %d 行' % (sum(1 for ln in raw if ln in exact)))
    print('   仅行尾空白不同的行 %d 行：%s'
          % (len(space_only), [x[-40:] for x in space_only] if space_only else '无'))
    print('   日志里有、NOTES 里没有的行 %d 行：' % len(miss))
    for ln in miss:
        print('     | %s' % ln)
    print('')

# 反向：NOTES 里引用的 case/slot 行是不是都来自日志（抽查关键前缀）
print('== 关键前缀在 NOTES 中的条数 ==')
for pref in ['  case0', '  case1', '       v218: b=', '       v226: b=',
             '         slot ', '     same(逐字节)=', '     退化统计:',
             '       例：i=', '     逐槽证据']:
    print('   %-22s %d' % (pref, sum(1 for ln in nlines if ln.startswith(pref))))
sys.exit(0)
