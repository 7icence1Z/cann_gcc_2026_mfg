# -*- coding: utf-8 -*-
"""c6 的 `i` 平面（`out[0, slot]`）：先做**代码地图**，再做插桩。

只回答 lead 的五件事，全部要 `[行号]`：
  ① `i` 平面在哪几行写、什么粒度、每查询几次 DMA、每次多少字节；
  ② 它与什么串在一起（`PipeBarrier` / `SetFlag-WaitFlag` / `V→S` 还是本来并发）；
  ③ 能否提到查询循环外（整个批次一次铺好）⇒ UB 要多占多少、会不会越 188 KB（要读 `RadiusCellUB` 的 cap）；
  ④ `ignore_same_index` 会不会让 `i` 平面某些槽变成 `-1`（若会，"整行恒等于 i" 不成立 ⇒ 方案是否存在的前提）；
  ⑤ `r=0` / 全未命中 / 命中顶满 `K` 三种退化下，`i` 平面还是整行 `i` 吗。

本脚本只读文件、只打印，不改任何东西。基线用 **`v940-c2vec`（冻结父包）** 的行号；
`v1593-ybulk` 里 L1135 之后整体 +52 行，其余逐字节相同。

用法: python -B build/cb01/cliff/_c6_iplane.py [map|win]
"""
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v940-c2vec', 'op_kernel', 'radius.cpp')

with io.open(PKG, encoding='utf-8', newline='') as f:
    L = f.read().split('\n')


def show(pat, label, rx=None, limit=200):
    """打印所有匹配行的 行号 + 原文（带缩进裁剪）。"""
    r = re.compile(rx or pat, re.I)
    hits = [(i + 1, s) for i, s in enumerate(L) if r.search(s)]
    print('--- %s  (%d 处) ---' % (label, len(hits)))
    for n, s in hits[:limit]:
        print('%5d| %s' % (n, s.rstrip()[:170]))
    if len(hits) > limit:
        print('   …… 省略 %d 处' % (len(hits) - limit))
    print('')
    return [n for n, _ in hits]


def win(a, b, tag):
    print('=== [%s] L%d–L%d ===' % (tag, a, b))
    for i in range(a - 1, min(b, len(L))):
        print('%5d| %s' % (i + 1, L[i].rstrip()[:175]))
    print('')


mode = sys.argv[1] if len(sys.argv) > 1 else 'map'

if mode == 'map':
    print('总行数 %d\n' % len(L))
    # 两个写端 GloblaTensor：L1374/L1375（gw0/gw1）与 L1590/L1591（g0/g1）
    show(None, '① 写端 GlobalTensor 声明', r'GlobalTensor<int64_t>\s*(gw0|gw1|g0|g1)')
    # 写 `i` 平面的所有形态：Duplicate / SetValue / DataCopyPad 到 out
    show(None, '② 落盘调用（DataCopyPad / DataCopy / Duplicate / SetValue）',
         r'(DataCopyPad|DataCopy)\s*\(\s*(gw0|gw1|g0|g1|o[A-Za-z]*)')
    show(None, '③ Duplicate / 填充（-1 或 i）', r'Duplicate\s*\(|SetValue\s*\(\s*(0|1)\s*,')
    show(None, '④ 常量 -1 / (-1', r'-1\s*\)|=\s*-1|,\s*-1\s*[,)]')
    show(None, '⑤ RadiusCellUB 定义与 cap', r'RadiusCellUB|cap\s*=|//\s*cap|188|192|KB')
    show(None, '⑥ 屏障与 flag', r'PipeBarrier<|SetFlag<|WaitFlag<')
    show(None, '⑦ 落盘入口函数', r'^\s*(static\s+)?\w[\w:<>, ]*\s+Radius\w*\(\s*$|^\s*(__aicore__\s+)?(static\s+)?\w[\w:<>, ]*Radius\w+\(')
elif mode == 'win':
    a = int(sys.argv[2])
    b = int(sys.argv[3])
    win(a, b, 'manual')
else:
    print('用法: map | win A B')
