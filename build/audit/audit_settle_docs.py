# -*- coding: utf-8 -*-
"""Post-settlement audit: control chars, relative links, doc/ledger consistency."""
import io, os, re, sys

ROOT = os.getcwd()
FILES = [
    'build/overnight/SETTLE_1119.md',
    'build/ut218/REPORT.md',
    'ops/radius/v296-ptrxtail/NOTES.md',
    'AGENTS.md',
]
bad = 0
for rel in FILES:
    b = open(rel, 'rb').read()
    txt = b.decode('utf-8')
    ctrl = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
    cr = txt.count('\r')
    bom = b.startswith(b'\xef\xbb\xbf')
    print(f'{rel}: bytes={len(b)} CR={cr} ctrl={len(ctrl)} bom={bom} lines={txt.count(chr(10))}')
    if ctrl or cr or bom:
        bad += 1

print('\n--- relative link check (touched docs) ---')
linkre = re.compile(r'\]\((?!https?:|#)([^)\s]+)\)')
for rel in FILES:
    base = os.path.dirname(rel)
    txt = io.open(rel, encoding='utf-8', newline='').read()
    for m in linkre.finditer(txt):
        target = m.group(1).split('#')[0]
        if not target:
            continue
        p = os.path.normpath(os.path.join(base, target))
        if not os.path.exists(p):
            print(f'  BROKEN {rel} -> {target}   (resolved {p})')
            bad += 1
        else:
            print(f'  ok     {rel} -> {target}')

print('\n--- key claims re-check ---')
settle = io.open('build/overnight/SETTLE_1119.md', encoding='utf-8', newline='').read()
for needle in ['96 Pass / 11 WA / 2 编译错 / 2 TLE', '26 发连续', '1/m', '0.05', '±0.2',
               '111 炮', 'FIRE_1119.md', '分辨率']:
    assert needle in settle, needle
print('  settle contains all key phrases')

# 台账行数
rows = [l for l in io.open('build/shotlog.tsv', encoding='utf-8', newline='') if l.strip()]
print('  shotlog rows (incl header):', len(rows))
print('\nRESULT:', 'FAIL' if bad else 'PASS', 'bad =', bad)
sys.exit(1 if bad else 0)
