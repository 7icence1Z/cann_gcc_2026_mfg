# -*- coding: utf-8 -*-
"""收尾修 NOTES.md 的三处措辞（行数/量级推断/目录）。"""
import io

P = 'ops/radius/v2099-c6-csr-unlock/NOTES.md'
t = io.open(P, encoding='utf-8', newline='').read()

pairs = [
    ('- 目录：`ops/radius/v2099-c6-csr-unlock/`（4 个文件）',
     '- 目录：`ops/radius/v2099-c6-csr-unlock/`（**4 个提交文件** ＋ 本 `NOTES.md`）'),
    ('- **[3/4] 父包同 34 例跑一遍**',
     '- **[3/4] 父包同 46 例跑一遍**'),
    ('''  c6 一旦真进 CSR，量级应与 c4 同族（c4 的 CSR 在判题机是 **584.988 → 557.2 µs 级**的深坑格，
  但 c6 的 `m·n` 比 c4 小两个数量级，且 CSR 的复杂度是 `n + m·(候选)`，不是 `m·n`）。''',
     '''  c6 一旦真进 CSR，量级应与 c4 同族（判题机 c4 是 `584.988 µs` 量级 —— `v1702-bd20all`，40 核；
  而 c6 的 `m·n` 比 c4 小两个数量级，CSR 的成本是 `n + m·(候选)` 而非 `m·n`）
  ⇒ **这只是量级推断，不是预测**；兑现与否只看预登记判据 2。'''),
]

for a, b in pairs:
    n = t.count(a)
    print('[%d] %s' % (n, a.splitlines()[0][:48]))
    assert n == 1, 'anchor not unique: %r' % a[:40]
    t = t.replace(a, b)

io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
raw = open(P, 'rb').read()
ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
print('bytes', len(raw), 'CRLF', raw.count(b'\r\n'), 'ctrl', len(ctrl), 'lines', t.count('\n'))
