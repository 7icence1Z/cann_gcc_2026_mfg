# -*- coding: utf-8 -*-
"""Final wording fixes on the shot-39 record."""
import io
import os

def read(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()

def write(p, t):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)

FIRE = os.path.join('build', 'overnight', 'FIRE_1118.md')
NOTES = os.path.join('ops', 'radius', 'v268-gated', 'NOTES.md')

# ---- NOTES: 4 对而不是 3 对 ----
t = read(NOTES)
a = '这是第 **3** 个"同配置两次发射"的证据对，也是**第一个单核条件下的**'
b = '这是第 **4** 个"同配置两次发射"的证据对，也是**第一个单核条件下的**'
assert a in t
t = t.replace(a, b)
write(NOTES, t)

# ---- FIRE: 补第二发多核耗时 + 去掉错误的 AGENTS 指向 ----
t = read(FIRE)
a2 = ('   （"落在多核带 ⇒ 判题给了多核 ⇒ 证伪 `m₂ = 20`"）**不成立**：用例 2 的单核耗时 `12.280 µs`\n'
      '   与多核 `11.507 µs` 只差 `6.7%`，加上 `±0.2` 的抽签摆动 ⇒ **本炮分辨不出用例 2 的核数**。')
b2 = ('   （"落在多核带 ⇒ 判题给了多核 ⇒ 证伪 `m₂ = 20`"）**不成立**：用例 2 的单核耗时 `12.280 µs`\n'
      '   与多核 `11.507 µs` 只差 `6.7%`，而多核那两发**自己**就差 `1.35 µs`（`11.507` vs `10.16`，8 文件逐字节相同），\n'
      '   本包 `11.347 µs` 正落在多核自身的噪声带里；加上 `±0.2` 的抽签摆动 ⇒ **本炮分辨不出用例 2 的核数**。')
assert a2 in t
t = t.replace(a2, b2)

a3 = "   `AGENTS.md` 17:1x 那条\"*用例 1 为何仍在多核*\"的硬条件是 `K₁ <= 37`，实测落在这条界内。"
b3 = "   包 `NOTES.md` §3 给的硬条件是 `K₁ <= 37`，实测落在这条界内。"
assert a3 in t
t = t.replace(a3, b3)
write(FIRE, t)

for p in (NOTES, FIRE):
    x = read(p)
    ctrl = [hex(ord(c)) for c in x if ord(c) < 0x20 and c not in '\n\t']
    print('%-28s bytes=%-7d ctrl=%d CR=%d' % (os.path.basename(p), len(x.encode()), len(ctrl), x.count('\r')))
    assert not ctrl and x.count('\r') == 0
print('OK')
