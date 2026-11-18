# -*- coding: utf-8 -*-
"""历史包文档卫生：去 BOM、CRLF->LF、补末尾换行；精确还原两处反引号事故（0x08）。
只动结构，不改任何结论/数字。
"""
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))

# 精确还原：当年 PowerShell 把 "`b" 变成 0x08（退格）、"`（" 掉了反引号
REPAIR = {
    'ops/radius/v10/NOTES.md': [
        ('补丁可复现：\x08uild/patch_v10.py（', '补丁可复现：`build/patch_v10.py`（'),
    ],
    'ops/radius/v11/NOTES.md': [
        ('补丁可复现：\x08uild/patch_v11.py（', '补丁可复现：`build/patch_v11.py`（'),
    ],
}

files = []
for dirpath, _, filenames in os.walk(os.path.join(ROOT, 'ops', 'radius')):
    for fn in filenames:
        if fn in ('NOTES.md', 'README.md'):
            files.append(os.path.join(dirpath, fn))
for extra in ['README.md', 'AGENTS.md', 'ops/radius/CONTRACT.md', 'ops/radius/SHOTS.md',
              'ops/radius/LEDGER.md', 'data/STATEMENT_MAP.md']:
    files.append(os.path.join(ROOT, extra.replace('/', os.sep)))

n_bom = n_crlf = n_nl = n_repair = 0
touched = []
for p in sorted(set(files)):
    if not os.path.exists(p):
        continue
    rel = os.path.relpath(p, ROOT).replace(os.sep, '/')
    with io.open(p, 'rb') as f:
        raw = f.read()
    orig_raw = raw
    if raw.startswith(b'\xef\xbb\xbf'):
        raw = raw[3:]
        n_bom += 1
    txt = raw.decode('utf-8')
    before = txt
    for a, b in REPAIR.get(rel, []):
        assert txt.count(a) == 1, '%s: 反引号事故锚点命中 %d 次' % (rel, txt.count(a))
        txt = txt.replace(a, b)
        n_repair += 1
    if '\r\n' in txt or '\r' in txt:
        txt = txt.replace('\r\n', '\n').replace('\r', '\n')
        n_crlf += 1
    if not txt.endswith('\n'):
        txt += '\n'
        n_nl += 1
    if txt != before or raw != orig_raw[3 if orig_raw.startswith(b'\xef\xbb\xbf') else 0:]:
        pass
    new_raw = txt.encode('utf-8')
    if new_raw != orig_raw:
        bad = [c for c in txt if ord(c) < 0x20 and c != '\n']
        assert not bad, (rel, bad[:5])
        with io.open(p, 'wb') as f:
            f.write(new_raw)
        touched.append(rel)

print('改了 %d 个文件' % len(touched))
print('  去 BOM        : %d' % n_bom)
print('  CRLF/CR -> LF : %d' % n_crlf)
print('  补末尾换行    : %d' % n_nl)
print('  还原反引号事故: %d' % n_repair)
