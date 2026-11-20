# -*- coding: utf-8 -*-
"""更正推论 B（H_local_both 未被否）。"""
import io


def wr(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)
    b = open(p, 'rb').read()
    t = b.decode('utf-8')
    assert not [c for c in t if ord(c) < 0x20 and c not in '\n\t'], p
    assert b.count(b'\r\n') == 0, p
    print('%-42s %7dB' % (p, len(b)))


p = 'AGENTS.md'
t = open(p, encoding='utf-8', newline='').read()
assert t.count('\r\n') == 0
OLD = ('> **② `H_local_both`（`row0` 也局部）被历史读数**直接否掉**：它预测 `precision = f₀ ≤ 0.40`，\n'
       '> 而后缀族最低就是 `0.5125` ⇒ 硬冲突。**`v199` 不必再发（省一炮）**，它从"先验最低"升级为"已被否"。')
NEW = ('> **② `H_local_both`（`row0` 也局部）：先前写的"被否"是错的，已撤回。**\n'
       '> 按正确分解它的预测是 `precision = f·f₀`（`f` = 我们填上的槽占比、`f₀` = 批 0 的槽占比），\n'
       '> 把 `f = 1` 当成结构常量才会得到 `p ≤ 0.40` 的"硬冲突"——而 `f` 随 shape 变（见下条 01:22 更正）。\n'
       '> ⇒ 它与后缀族 `0.5125–0.70` 相容的条件只是 **`f₀ ≥ 0.70`**（批 0 极偏），**并不荒谬**。\n'
       '> ⇒ `v199` 的处置从"已被否、不必发"改回 **"先验低、留作末位"**。')
assert t.count(OLD) == 1
t = t.replace(OLD, NEW, 1)
wr(p, t)
print('OK')
