#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""补 §5 复现脚本 + §5.1 原始读数（h83 的 SetValue 单价 / m=4 单块对照）。"""
import io, sys
P = r'D:\cann_gcc_2026_mfg\build\research\speed2\c3.md'
t = io.open(P, encoding='utf-8', newline='').read()
n0 = len(t)

def rep(old, new, tag):
    global t
    c = t.count(old)
    if c != 1:
        print('!! %s count=%d' % (tag, c)); sys.exit(1)
    t = t.replace(old, new, 1); print('ok ' + tag)

rep('bash h78_c1c7.sh         # 造表探针（n=256 vs 2048）+ 每遍单价（D=3−D=2）+ c1/c7 形状',
    'bash h78_c1c7.sh         # 造表探针（n=256 vs 2048）+ 每遍单价（D=3−D=2）+ c1/c7 形状\n'
    'bash h83_ntab2.sh        # 造表单价的干净对照：m=4 ⇒ 每核 1 查询、nb=1，只差 min(NB,n)=512/2048', 'S1')
rep('cat $V/logs/c3sweep{,2,3}.tsv', 'cat $V/logs/c3sweep{,2,3,5}.tsv', 'S2')
rep('fp16 D=2 m=400 K=64 n=131072       : 310.02                                            (与 m=800 的 553.58 联立)',
    '''fp16 D=2 m=400 K=64 n=131072       : 310.02                                            (与 m=800 的 553.58 联立)
fp16 D=2 m=4   K=64 r=0 (每核 1 查询): n=512 12.34 | n=2048 28.84                        (Δ16.50 µs = 2×1536 次 SetValue ⇒ 9.7 cycle/次)
fp16 D=2 m=800 K=64 r=0 n 扫描      : 256 53.04 | 512 47.98 | 1024 61.22 | 1536 63.06 | 2048 66.46 | 4096 69.38 | 16384 70.20
                                      (m=800 这一组抖动大；n≥2048 三段应相等，实测差 3.7 µs ⇒ r=0 不解码跳块)''', 'S3')

io.open(P, 'w', encoding='utf-8', newline='').write(t)
print('chars %d -> %d' % (n0, len(t)))
