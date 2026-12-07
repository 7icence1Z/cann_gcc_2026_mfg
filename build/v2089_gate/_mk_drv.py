# -*- coding: utf-8 -*-
"""从 build/v2088_gate/drv2085.cpp 派生本目录的 drv2089.cpp（只改探针宏名/打印行/注释头）。"""
import io
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))

shutil.copyfile(os.path.join(ROOT, 'build', 'v2088_gate', '_sortstub.h'),
                os.path.join(HERE, '_sortstub.h'))

s = io.open(os.path.join(ROOT, 'build', 'v2088_gate', 'drv2085.cpp'),
            encoding='utf-8', newline='').read()

REP = [
    ('// [v2085-c6-pfx256 专用驱动]  纯 CPU 语义模拟：不碰真机、不碰待提交包。',
     '// [v2089-c6-tier2 专用驱动]  纯 CPU 语义模拟：不碰真机、不碰待提交包。'),
    ('//                  用途：验证本包**唯一改动**（`B1: 512→256` + `TB: 8→16`）的输出',
     '//                  用途：验证本包**唯一改动**（新增 `[0,1024)` 第二档批量预扫 TB2=4/B2=1024）的输出'),
    ('//          PROBE q=.. fast=.. g16=.. g8=.. g4=.. g1=..（`-DV2085_MPROBE` 才打印；',
     '//          PROBE q=.. fast=.. t2grp=.. t2q=.. t2hit=.. g16=.. g8=.. g4=.. g1=..'
     '（`-DV2089_MPROBE` 才打印；'),
    ('//                  g16/g8/g4/g1 = 走 16 / 8 / 4 宽批 / 全慢路的**组数**）',
     '//                  t2grp/t2q/t2hit = 第二档**真的开了几组 / 试了几条查询 / 兑现了几条**；'
     ' g16/g8/g4/g1 = 16 / 8 / 4 宽批 / 全慢路的组数）'),
    ('#ifdef V2085_MPROBE', '#ifdef V2089_MPROBE'),
    ('fprintf(stderr, "PROBE q=%lld fast=%lld g16=%lld g8=%lld g4=%lld g1=%lld\\n",',
     'fprintf(stderr, "PROBE q=%lld fast=%lld t2grp=%lld t2q=%lld t2hit=%lld'
     ' g16=%lld g8=%lld g4=%lld g1=%lld\\n",'),
    ('            g_p285_q, g_p285_fast, g_p285_g16, g_p285_g8, g_p285_g4, g_p285_g1);',
     '            g_p289_q, g_p289_fast, g_p289_t2grp, g_p289_t2q, g_p289_t2hit,\n'
     '            g_p289_g16, g_p289_g8, g_p289_g4, g_p289_g1);'),
]
for a, b in REP:
    if a not in s:
        raise SystemExit('MISS: ' + a[:70])
    s = s.replace(a, b)

out = os.path.join(HERE, 'drv2089.cpp')
with io.open(out, 'w', encoding='utf-8', newline='\n') as f:
    f.write(s)
print('drv2089.cpp %d B' % len(s.encode('utf-8')))
