# -*- coding: utf-8 -*-
"""AGENTS.md: final stop decision + pointer to SETTLE_1119.md."""
import io

P = 'AGENTS.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in t

OLD = ('> **🛑 用户 2026-11-19 00:3x 决定：不再发炮，转文档阶段**'
       '（09:19 又开：CPU 实例可用、每发先本地验证、间隔自定但省额度）。')
assert OLD in t

NEW = ('> **🛑🛑 2026-11-19 15:5x 用户决定：终局停炮（本轮 19 炮打完，额度剩 31 不动）。**\n'
       '> **结算文档 = [`build/overnight/SETTLE_1119.md`](build/overnight/SETTLE_1119.md)** '
       '（含分辨率定理、已闭轴全表、精确残量、交接清单）——**接手先读它**。\n'
       '> **为什么停（定量，不是"想不出来"）**：一条查询对 `p` 的最大贡献 = `1/m`；`m₂ = 20` ⇒ `0.05`，'
       '而噪声垫 `±0.2` ⇒ **逐查询/逐批的结构假设不可裁决**。唯一没关的轴（槽↔查询对应 / 批结构）'
       '恰恰是逐批的 ⇒ 结构性死锁。（此前 09:19 短暂复开：CPU 实例可用、每发先本地验证。）')

t = t.replace(OLD, NEW, 1)

# 顶部"现状"第一行补一句终局状态，便于一眼看到
OLD2 = '> 用例 1 稳定 Pass；**用例 2 从未到 1.0**。'
if OLD2 in t:
    t = t.replace(OLD2, '> 用例 1 稳定 Pass（**96/111**，最近 **26 发连续** Pass）；**用例 2 从未到 1.0**。', 1)

io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('AGENTS ok', len(t.encode('utf-8')))
