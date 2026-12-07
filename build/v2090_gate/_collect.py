# -*- coding: utf-8 -*-
import io, hashlib, re, os

PKG = 'ops/radius/v2090-f3-s24-scalar'
PAR = 'ops/radius/v2072-t11-combo'

log = io.open('build/v2090_gate/_gate.log', encoding='utf-8', newline='').read().split('\n')
cases = []
for l in log:
    s = l.strip()
    if 'A==B:' in s:
        cases.append(s)
print('cases with A==B line:', len(cases))
bad = [c for c in cases if 'A==B: True' not in c or not c.endswith('PASS')]
print('bad:', len(bad))
for c in bad:
    print('  !!', c[:150])

print('\n--- \u9010\u4f8b\u8868 ---')
for c in cases:
    m = re.match(r'(\S+)\s+n=(\d+)\s+m=(\d+)\s+d=(\d)\s+k=(\d+)\s+r=(\S+)\s+f16=(\d)\s+ign=(\d)', c)
    ok = re.search(r'ok=(\d+)/(\d+)', c)
    nq = re.search(r'nqsum=(\d+)/(\d+)', c)
    s32 = re.search(r'sort32=(\d+) mrgsort=(\d+)', c)
    print('| `%s` | %s | %s/%s | %s/%s | %s | %s |' % (
        m.group(1), c.split('A==B: True')[0].split('hot=')[1].split()[0] if 'A==B: True' in c else '?',
        ok.group(1), ok.group(2), nq.group(1), nq.group(2), s32.group(1), s32.group(2)))

print('\n--- \u6587\u4ef6\u72b6\u6001 ---')
tot = 0
for rel in ['op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h', 'op_kernel/radius.cpp']:
    p = os.path.join(PKG, rel)
    raw = open(p, 'rb').read()
    txt = io.open(p, encoding='utf-8', newline='').read()
    md5 = hashlib.md5(raw).hexdigest()
    pm = hashlib.md5(open(os.path.join(PAR, rel), 'rb').read()).hexdigest()
    tot += len(raw)
    print('%-30s %8d B  CRLF=%-3d lines=%-5d %s  %s' % (
        rel, len(raw), txt.count('\r\n'), txt.count('\n') + 1, md5, 'SAME-as-parent' if md5 == pm else 'CHANGED'))
print('4 \u4e0a\u4f20\u6587\u4ef6\u603b\u8ba1 %d B  (\u9884\u7b97 399360, \u4f59 %d)' % (tot, 399360 - tot))
print('NOTES.md %d B' % os.path.getsize(os.path.join(PKG, 'NOTES.md')))
