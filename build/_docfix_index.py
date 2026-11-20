# -*- coding: utf-8 -*-
"""DOCS_INDEX：把 SHOTS.md 改成"自动块"口径、补 fillaudit 正本、修正 AGENTS 字节阈值。"""
import io
ERRS = []
def rd(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        t = f.read()
    assert '\r\n' not in t, p
    return t
def wr(p, t):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)
    with io.open(p, encoding='utf-8', newline='') as f:
        back = f.read()
    assert '\r\n' not in back, p
    bad = [c for c in back if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, (p, bad[:5])
def rep(t, tag, old, new):
    c = t.count(old)
    if c != 1:
        ERRS.append('%s  count=%d  %r' % (tag, c, old[:70]))
        return t
    return t.replace(old, new)

P = 'build/DOCS_INDEX.md'
t = rd(P)

t = rep(t, 'I0',
    '| [`ops/radius/CONTRACT.md`](../ops/radius/CONTRACT.md) | 契约卡（题面 20 条逐条落成可检验行为） | 题面读出新东西才改 |',
    '| [`build/fillaudit/REPORT.md`](fillaudit/REPORT.md) | **"我们确实把每个槽都写了"的代码级正本**（`kcap=0` 两支填槽循环逐字相同、90000 组 `(m,bn)` 块端点零缺口、24 次本地多批跑 0 未写槽） | 只在改 kernel 填槽逻辑后重跑；结论摘进 `ANCHOR_REPORT.md` §16 |\n'
    '| [`ops/radius/CONTRACT.md`](../ops/radius/CONTRACT.md) | 契约卡（题面 20 条逐条落成可检验行为） | 题面读出新东西才改 |')

t = rep(t, 'I1',
    '（**每次加内容前先看字节数，> 48 KB 就要归档**）',
    '（**每次加内容前先看字节数：注入预算是 65536 B，超过 ~50 KB 就要把被取代的历史块移到归档**；'
    '2026-11-18 14:1x 实测 49.0 KB）')

t = rep(t, 'I2',
    '| [`ops/radius/SHOTS.md`](../ops/radius/SHOTS.md) | 原始发射日志（只记"开了几炮"，到 11-18 11:3x） | 每炮的源码字节数（`tiling_h/host_cpp/kernel_cpp`）与 sid 原文；**表的读数索引已被 `shotlog.tsv` 取代** |',
    '| [`ops/radius/SHOTS.md`](../ops/radius/SHOTS.md) | 发射日志。`<!-- AUTO-SHOTS -->` 自动块**由 `python tools/shots.py table --md` 生成**（现 78 炮全量表，到 `v260` 13:48） | 表体可直接查；**但三要素正本仍是 `build/shotlog.tsv`**。自动块禁止手改；手写部分（源码字节数 / 备注）只到 11-18 11:3x |')

wr(P, t)
print('→ DOCS_INDEX %d B' % len(t.encode('utf-8')))
print('\n===== 未命中 =====')
print('\n'.join(ERRS) if ERRS else '（无）')
