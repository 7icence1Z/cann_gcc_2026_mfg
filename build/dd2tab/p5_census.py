# -*- coding: utf-8 -*-
import io, re
p = r'build\dd2tab\gate2_uslean32.log'
raw = open(p, 'rb').read()
enc = 'utf-16' if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8'
t = raw.decode(enc, 'replace').split('\n')
rows = [l for l in t if re.search(r'\s+b40 (PASS|FAIL)', l)]
print('rows=%d' % len(rows))
eqm = [l for l in rows if '==m' in l]
dash = [l for l in rows if ' -- ' in l]
okfull = [l for l in rows if '空核 0' in l]
empty = [l for l in rows if re.search(r'空核[1-9]', l)]
d2 = [l for l in rows if 'd2' in l]
print('Σnq==m rows = %d ; `--`(薄路门拒绝) rows = %d ; 空核0 rows = %d ; 有空核 rows = %d ; D2 行 = %d' % (
    len(eqm), len(dash), len(okfull), len(empty), len(d2)))
print('--- 空核/不满载的行（逐行 ok）---')
for l in empty:
    print('  ' + l.strip()[:110])
print('--- 薄路门拒绝(--)的行 ---')
for l in dash:
    print('  ' + l.strip()[:110])
print('--- D2 行（ok 分布）---')
for l in d2:
    print('  ' + l.strip()[:110])
