# -*- coding: utf-8 -*-
"""把 build/research/gridbail/S13.md 追加成 NOTES 的 §13，并把标题/别人的 sid 处理干净。

- 标题：用户的纪律要求「包内 NOTES 只写自己那一炮的 sid；引用别人的炮只用包名」，
  所以继承来的 §9/§12 里的 sid 一律换成 `build/shotlog.tsv` 指引（防 tools/shots.py collect 误认炮）。
- 输出：UTF-8、LF（`\\r\\n` 必须为 0，否则 pre_submit A6 拦包）。
"""
import hashlib
import io

NOTE = r'ops\radius\v339-gridbail\NOTES.md'
S13 = r'build\research\gridbail\S13.md'

OLD_TITLE = '# v327-vecgate3 —— fp32 单批：向量门控扫描（**把每个"本地不可验证"都做成不致命**）'
NEW_TITLE = ('# v339-gridbail —— 给网格加两道收益门（摊薄门 + 剪枝自检门）\n'
             '> **本包 = `v332-gridtile-fp32`（第 144 炮的现役最好包）+ 门控代码**；\n'
             '> §1–§12 是继承来的证据链（原样保留，§12 是第 144 炮的读数与病灶定位），\n'
             '> **本包的权威章节是 §13**。旧标题「v327-vecgate3」只属于历史上的 v327 包。')

t = io.open(NOTE, encoding='utf-8', newline='').read()
assert t.startswith(OLD_TITLE), t[:120]
t = NEW_TITLE + t[len(OLD_TITLE):]

for sid in ('6aff4cec85ad43bbe0199842', '6aff2e9a85ad43bbe0e6792b'):
    t = t.replace('sid `%s`' % sid, 'sid 见 `build/shotlog.tsv`')
    assert sid not in t, sid

if not t.endswith('\n'):
    t += '\n'
s13 = io.open(S13, encoding='utf-8', newline='').read()
t = t.rstrip('\n') + '\n' + s13.strip('\n') + '\n'
t = t.replace('\r\n', '\n')

with io.open(NOTE, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t)

raw = open(NOTE, 'rb').read()
txt = raw.decode('utf-8')
ctrl = [hex(ord(c)) for c in txt if ord(c) < 0x20 and c not in '\n\t']
print('bytes=%d crlf=%d lines=%d md5=%s' % (len(raw), raw.count(b'\r\n'), raw.count(b'\n'),
                                             hashlib.md5(raw).hexdigest()))
print('ctrl=%s' % (ctrl,))
print('head:\n%s' % '\n'.join(txt.split('\n')[:6]))
