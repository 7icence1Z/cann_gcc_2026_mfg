# -*- coding: utf-8 -*-
"""Correct two stale facts in AGENTS.md (net-budget guarded)."""
import io, hashlib

P = 'AGENTS.md'
t = io.open(P, encoding='utf-8', newline='').read()
n0 = len(t.encode('utf-8'))
assert n0 == 64530, n0
assert '\r' not in t
CAP = 65140

OLD1 = '（c1 3 块/225 查询、c7 2 次、c3 40/40 核、c6 40/40 核×8 次/核）；**c2（L1792）与 c8（L1857）恒 0**（门里有 `!a.seg`）；'
NEW1 = ('（c1 3 块/225 查询、c7 2 次、c3 40/40 核、c6 40/40 核×8 次/核）；'
        '🔴**「c2/c8 恒 0」只对 `v1231-idrow` 成立，基线不是**：`v940` **无 `rowOK`**（grep 零命中），'
        '整行写回门是 `bs`（L1111–1114）**不含 `a.seg`** ⇒ **c2/c8 早就在走整行 `DataCopyPad`**；'
        '`!a.seg` 只活在 `v1231-idrow` 自己的门（L1280–1281，理由是 `g` 全局号要换映射，'
        '而 `v940` 已在 `RadiusRunSegVecF32` L1789–1791 逐批算好）。')

OLD2 = '   **没测过**的是「命中先攒进 query-tile 的 UB、再按输出行分段落盘」⇒ 写端要**并进 query-tile 路径当配套阶段**，不单独立项。'
NEW2 = '   🔴**「命中先攒进 UB、再按输出行分段落盘」= burst sink 本身，`v372` 起 8/8 在跑，不是未测杠杆，别再派工**；写端仍要**并进 query-tile 当配套阶段**，不单独立项。'

assert t.count(OLD1) == 1, t.count(OLD1)
assert t.count(OLD2) == 1, t.count(OLD2)

out = t.replace(OLD1, NEW1).replace(OLD2, NEW2)
n1 = len(out.encode('utf-8'))
d1 = len(NEW1.encode('utf-8')) - len(OLD1.encode('utf-8'))
d2 = len(NEW2.encode('utf-8')) - len(OLD2.encode('utf-8'))
print('d1 %+d  d2 %+d  total %+d' % (d1, d2, n1 - n0))
assert n1 <= CAP, (n1, CAP)

assert out.encode('utf-8').count(b'\r\n') == 0
io.open(P, 'w', encoding='utf-8', newline='\n').write(out)
chk = io.open(P, encoding='utf-8', newline='').read()
n2 = len(chk.encode('utf-8'))
print('AGENTS %d -> %d B   headroom %d' % (n0, n2, CAP - n2))
print('md5', hashlib.md5(chk.encode('utf-8')).hexdigest().upper())
print('CRLF', chk.encode('utf-8').count(b'\r\n'),
      'ctrl', len([c for c in chk if ord(c) < 0x20 and c not in '\n\t']))
for k in ['rowOK', 'burst sink', '恒 0']:
    print('  %-12s %d' % (k, chk.count(k)))
