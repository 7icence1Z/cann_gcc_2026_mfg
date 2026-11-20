# -*- coding: utf-8 -*-
"""把「bx₂≥2 由 v115 自己证明」补进 FIRE_1118.md §4.1。"""
import io

p = 'build/overnight/FIRE_1118.md'
t = open(p, encoding='utf-8', newline='').read()
assert t.count('\r\n') == 0

ANCHOR = '⇒ 用例 1 的读数是"**确认**"，不是"探索"；**本发唯一有新信息的字段是用例 2**。'
assert t.count(ANCHOR) == 1, t.count(ANCHOR)

ADD = '''

**★ 先答掉一个会让这一发变成"`v169` 复读"的疑问**：若 `bx₂ = 1`，则 `seg` 关 ⇒ `v202 ≡ v169` ⇒ 用例 2 只会再读出 ≈`0.50625`，**零信息**。
钉死 **`bx₂ ≥ 2`** 用的是 **`v115` 自己**（不是 `v151`，那只证明 `by₂ ≥ 2`）：
`v115-suffixlocal:275` 与 `v202-faithful:283` 是**同一句** `args_.seg = (td.bx > 1u);`（刚 grep 复核；`v169-fullscan:281` 是 `args_.seg = false;`），
而 `v115` 在用例 2 上读出 **`0.70` / `0.5875`**，**都不是** `v169` 的 `0.50625` ⇒ `v115` 的 `seg` 分支**确实执行过** ⇒ **`bx₂ ≥ 2`**
⇒ `v202` 的同一句门控在用例 2 上**必然打开** ⇒ 这一发读的是"闭窗 + 全局号"的真值，不是全量窗的重播。
（顺带更正一条口径：`v151` 的 `0.16875` 只能证 `by₂ ≥ 2`；若 `bx₂ = 1`，它那支还会对 `px[b] (b≥1)` 越界读，
所以那个读数**不能**单独当"闭窗很差"的证据——此事与 `v202` 无关，`v202` 有 `b < a.bx` 守卫。）'''
t = t.replace(ANCHOR, ANCHOR + ADD, 1)

with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t)

b = open(p, 'rb').read()
s = b.decode('utf-8')
ctrl = [c for c in s if ord(c) < 0x20 and c not in '\n\t']
print('%s %dB %d lines crlf=%d ctrl=%d' % (p, len(b), s.count('\n'), b.count(b'\r\n'), len(ctrl)))
assert not ctrl and b.count(b'\r\n') == 0
i = s.find('★ 先答掉')
print('插入位置 OK, 行号 =', s[:i].count('\n') + 1)
