# -*- coding: utf-8 -*-
"""Verify build/refsdeep/dump/*.md are byte-identical to code_cann.jsonl `content`
fields, and report the true line counts (so citations use the right numbers)."""
import io, json, os, hashlib

SRC = os.path.join('refs', '\u7b97\u5b50\u5e93_JSONL\u6570\u636e\u96c6', '\u7b97\u5b50\u5e93_JSONL', 'code_cann.jsonl')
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
recs = {}
with io.open(SRC, 'r', encoding='utf-8', newline='') as f:
    for i, line in enumerate(f, 1):
        if i in NAMES:
            recs[i] = json.loads(line)
        if i > max(NAMES):
            break


def norm(s):
    return s.replace('\r\n', '\n').replace('\r', '\n')


print('jsonl_line\tdump\tsame_bytes\tcontent_lines\tmeta_lines\tcontent_crlf\tcontent_lonecr')
for ln, name in sorted(NAMES.items()):
    p = os.path.join('build', 'refsdeep', 'dump', name + '.md')
    dump = open(p, 'rb').read()
    content = norm(recs[ln].get('content') or '').encode('utf-8')
    nlines = content.count(b'\n') + (0 if content.endswith(b'\n') else 1)
    raw = recs[ln].get('content') or ''
    print('%d\t%s\t%s\t%d\t%s\t%d\t%d' % (
        ln, name, dump == content, nlines, recs[ln].get('lines'),
        raw.count('\r\n'), raw.count('\r') - raw.count('\r\n')))
