# -*- coding: utf-8 -*-
"""Step 1: dump the 5 distinct docs to build/refsdeep/dump/ as LF-only UTF-8.
Also verify the promax mirror copies (7536-7539 / 6914) are byte-identical to 4585-4588 / 3963.
"""
import json, io, os, hashlib

SRC = os.path.join('refs', '\u7b97\u5b50\u5e93_JSONL\u6570\u636e\u96c6', '\u7b97\u5b50\u5e93_JSONL', 'code_cann.jsonl')
OUT = os.path.join('build', 'refsdeep', 'dump')
os.makedirs(OUT, exist_ok=True)

NAMES = {
    3963: 'L3963_radius_task_doc',
    6914: 'L6914_radius_task_doc_promax',
    4585: 'L4585_KuaaMU_design',
    4586: 'L4586_gcw_design',
    4587: 'L4587_ty1202_design',
    4588: 'L4588_zhouzirui_design',
    7536: 'L7536_KuaaMU_design_promax',
    7537: 'L7537_gcw_design_promax',
    7538: 'L7538_ty1202_design_promax',
    7539: 'L7539_zhouzirui_design_promax',
}
TARGETS = sorted(NAMES)

recs = {}
with io.open(SRC, 'r', encoding='utf-8', newline='') as f:
    for i, line in enumerate(f, 1):
        if i in NAMES:
            recs[i] = json.loads(line)
        if i > max(TARGETS):
            break

def norm(s):
    s = s.replace('\r\n', '\n').replace('\r', '\n')
    return s

rows = []
for ln in TARGETS:
    rec = recs[ln]
    content = norm(rec.get('content') or '')
    dst = os.path.join(OUT, NAMES[ln] + '.md')
    with io.open(dst, 'w', encoding='utf-8', newline='\n') as g:
        g.write(content)
    b = open(dst, 'rb').read()
    assert b'\r\n' not in b, 'CRLF found in ' + dst
    assert b'\r' not in b, 'lone CR found in ' + dst
    bad = [c for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, 'control chars in ' + dst
    md5 = hashlib.md5(b).hexdigest()
    nlines = b.count(b'\n') + (0 if b.endswith(b'\n') else 1)
    rows.append((ln, NAMES[ln] + '.md', len(b), nlines, md5, rec.get('team'), rec.get('path')))
    print('L%-5d %-32s %7dB %4d lines md5=%s team=%r' % (ln, NAMES[ln] + '.md', len(b), nlines, md5, rec.get('team')))

print()
print('--- mirror identity check ---')
for a, b in [(3963, 6914), (4585, 7536), (4586, 7537), (4587, 7538), (4588, 7539)]:
    ca = norm(recs[a].get('content') or '').encode('utf-8')
    cb = norm(recs[b].get('content') or '').encode('utf-8')
    print('L%d vs L%d : %s' % (a, b, 'IDENTICAL' if ca == cb else 'DIFFERENT (%d vs %d bytes)' % (len(ca), len(cb))))

with io.open(os.path.join(OUT, '_manifest.txt'), 'w', encoding='utf-8', newline='\n') as g:
    g.write('jsonl_line\tdump_file\tbytes\tlines\tmd5\tteam\tpath\n')
    for r in rows:
        g.write('%d\t%s\t%d\t%d\t%s\t%s\t%s\n' % r)
print('\nmanifest written.')
