# -*- coding: utf-8 -*-
"""编号勘误：`build/shotlog.tsv` 是唯一台账（151 条数据行 ⇒ 共 151 炮），
   ⇒ `v354-al256` = **第 151 炮**、`v355-mkword-novec` = **第 152 炮**。
本脚本只改**本会话自己写的**那几处（AGENTS §0 顶部块、v354 NOTES §6/§7），
并在 QUEUE 里加一行勘误，**不做全文 N→N−1 批量替换**（历史小节整段重编号风险大于收益）。
"""
import io, sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'


def rw(path, pairs, must_be_absent=()):
    p = ROOT + '\\' + path
    t = io.open(p, encoding='utf-8', newline='').read()
    assert '\r' not in t
    for a in must_be_absent:
        assert a not in t, '%s 里仍有 %r' % (path, a)
    n = 0
    for a, b in pairs:
        c = t.count(a)
        print('  %-46s x%d' % (a[:46], c))
        n += c
        t = t.replace(a, b)
    ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    assert not ctrl, 'ctrl %r' % ctrl[:8]
    io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
    print('%-40s %d B （改 %d 处）' % (path, len(t.encode('utf-8')), n))


print('== AGENTS.md ==')
rw('AGENTS.md', [
    ('台账 **152 炮**', '台账 **151 炮**'),
    ('第 152 炮 `v354-al256`（14 处槽位起点', '第 151 炮 `v354-al256`（14 处槽位起点'),
    ('| 151 | `v354-al256` | 槽位 256 B 取整 | c3 `507035` |',
     '| 151 | `v354-al256` | 槽位 256 B 取整 | c3 `507035` |'),
    ('## 🎯 第 153 炮 `v355-mkword-novec`', '## 🎯 第 152 炮 `v355-mkword-novec`'),
    ('**唯一还没被单独摘掉的 = `CompareScalar`。** 第 153 炮就是最后一步二分（见下）。',
     '**唯一还没被单独摘掉的 = `CompareScalar`。** 第 152 炮就是最后一步二分（见下）。'),
    ('剩余额度约 **33 发**（11-20 已用 17 发：137–152）。',
     '剩余额度约 **35 发**（11-20 已用 15 发：137–151）。'),
    ('## 0. 一句话现状（**2026-11-20 07:06：`256 B 对齐`定罪已被第 152 炮**证伪**',
     '## 0. 一句话现状（**2026-11-20 07:06：`256 B 对齐`定罪已被第 151 炮**证伪**'),
    ('第 153 炮 `v355-mkword-novec` 07:26:30 已武装**', '第 152 炮 `v355-mkword-novec` 07:26:30 已武装**'),
    ('> # 🚀🚀🚀 2026-11-20 07:06 **`256 B 对齐`无罪（152 炮仍崩 c3）；'
     '新定罪 = 压实三件套「真机零次成功执行」；153 炮已武装**',
     '> # 🚀🚀🚀 2026-11-20 07:06 **`256 B 对齐`无罪（151 炮仍崩 c3）；'
     '新定罪 = 压实三件套「真机零次成功执行」；152 炮已武装**'),
])
_a = io.open(ROOT + r'\AGENTS.md', encoding='utf-8', newline='').read()
for bad in ('台账 **152 炮**', '第 153 炮', '剩余额度约 **33 发**'):
    assert bad not in _a, 'AGENTS 里仍有 %r' % bad
print('  AGENTS 复查 OK：已无 "第 153 炮" / "152 炮" / "33 发"')

print('== v354 NOTES（只改炮号，其余不动）==')
rw(r'ops\radius\v354-al256\NOTES.md', [
    ('**第 152 炮**：sid `6aff7e8185ad43bbe052277b`', '**第 151 炮**：sid `6aff7e8185ad43bbe052277b`'),
    ('第 153 炮 `v355-mkword-novec` 就是那最后一步二分',
     '第 152 炮 `v355-mkword-novec` 就是那最后一步二分'),
    ('与第 147/148/149/150 炮**同一个读数**', '与第 146/147/148/149/150 炮**同一个读数**'),
], must_be_absent=('**第 152 炮**：sid',))

print('== QUEUE（加一行勘误，不重编号）==')
p = ROOT + r'\build\overnight\QUEUE_1120.md'
t = io.open(p, encoding='utf-8', newline='').read()
MARK = '### 7.10.13'
assert t.count(MARK) == 1
ERRATA = ('''### 7.10.13 第 151 炮实测 + 第 152 炮预登记（2026-11-20 07:0x）

> ⚠️ **编号勘误**：`build/shotlog.tsv` 是唯一台账，现 **151 条数据行 ⇒ 共 151 炮**
> （此前有把"行数含表头 152"当成"152 炮"的错法）。⇒ **`v354-al256` = 第 151 炮**、`v355-mkword-novec` = **第 152 炮**。
> 本文件 §7.10.11 / §7.10.12 里把 `v354` 写作"第 152 炮"，读到时**一律按 151 理解**；那里的"第 150/151 炮"指 `v350`/`v351`。
> 当日额度：11-20 已发 **15 发**（137–151），**剩 35**。
''')
t = t.replace(MARK, ERRATA, 1)
t = t.replace('#### 第 152 炮 `v354-al256`：**崩了，而且这次崩得有信息量**',
              '#### 第 151 炮 `v354-al256`：**崩了，而且这次崩得有信息量**', 1)
t = t.replace('#### 第 153 炮预登记：`v355-mkword-novec`', '#### 第 152 炮预登记：`v355-mkword-novec`', 1)
ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
assert not ctrl
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('QUEUE_1120.md                           %d B' % len(t.encode('utf-8')))

a = io.open(ROOT + r'\AGENTS.md', encoding='utf-8', newline='').read()
print('AGENTS.md 体积 = %d B（预算 65536，余量 %d）' % (len(a.encode('utf-8')), 65536 - len(a.encode('utf-8'))))
