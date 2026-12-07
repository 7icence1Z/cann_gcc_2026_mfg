# -*- coding: utf-8 -*-
"""判 v1602-idrowg 的血统：与 v940 / v1370 / v1231 逐字节比。"""
import os, difflib, hashlib

ROOT = r'ops\radius'
def kp(v):
    return os.path.join(ROOT, v, 'op_kernel', 'radius.cpp')

names = ['v940-c2vec', 'v1370-us4qt', 'v1231-idrow', 'v1602-idrowg']
data = {}
for v in names:
    p = kp(v)
    if not os.path.exists(p):
        print('MISSING', v)
        continue
    b = open(p, 'rb').read()
    data[v] = b
    print('%-16s %7d B  %d lines  md5 %s  crlf %d'
          % (v, len(b), b.count(b'\n'), hashlib.md5(b).hexdigest().upper(), b.count(b'\r\n')))

ref = 'v1602-idrowg'
if ref in data:
    rb = data[ref]
    rl = rb.decode('utf-8', 'replace').split('\n')
    for v in names:
        if v == ref or v not in data:
            continue
        vl = data[v].decode('utf-8', 'replace').split('\n')
        sm = difflib.SequenceMatcher(None, vl, rl, autojunk=False)
        ins = rep = dele = 0
        hunks = 0
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == 'equal':
                continue
            hunks += 1
            if tag == 'insert':
                ins += j2 - j1
            elif tag == 'delete':
                dele += i2 - i1
            else:
                rep += max(i2 - i1, j2 - j1)
        print('\n--- %s (ref=%s) ---' % (v, ref))
        print('  lines %d vs %d | hunks %d | insert %d | replace %d | delete %d | 总改动 %d'
              % (len(vl), len(rl), hunks, ins, rep, dele, ins + rep + dele))

    # v1370 的三个 QT 插入锚点是否存在于 v1602
    print('\n=== QT 锚点检查（v1370 相对 v940 的三处 insert）===')
    v940 = data.get('v940-c2vec')
    v1370 = data.get('v1370-us4qt')
    if v940 and v1370:
        a = v940.decode('utf-8', 'replace').split('\n')
        b = v1370.decode('utf-8', 'replace').split('\n')
        sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
        inserts = []
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag in ('insert', 'replace'):
                inserts.append((j1 + 1, b[j1:j2]))
        print('v1370 vs v940: %d 处 insert/replace' % len(inserts))
        rtext = rb.decode('utf-8', 'replace')
        for ln, chunk in inserts:
            # 取该 insert 的每一非空行，看是否在 v1602 里
            hits = 0
            tot = 0
            for c in chunk:
                s = c.strip()
                if not s:
                    continue
                tot += 1
                if s in rtext:
                    hits += 1
            print('  v1370 L%-5d  %d 行非空, v1602 命中 %d 行  %s'
                  % (ln, tot, hits, '急QT在' if hits == tot and tot else ('半在' if hits else 'TT缺QT')))
            if tot and hits < tot:
                for c in chunk:
                    s = c.strip()
                    if s and s not in rtext:
                        print('        缺: %s' % s[:150])
