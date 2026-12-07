# -*- coding: utf-8 -*-
import io, sys

def extract_func(path, sig_re):
    lines = open(path, encoding='utf-8').read().split('\n')
    start = None
    for i, l in enumerate(lines):
        if l.startswith(sig_re):
            start = i
            break
    if start is None:
        return None, None
    depth = 0; started = False; out = []
    i = start
    while i < len(lines):
        ln = lines[i]; out.append(ln)
        for ch in ln:
            if ch == '{': depth += 1; started = True
            elif ch == '}': depth -= 1
        if started and depth == 0:
            break
        i += 1
    return start + 1, '\n'.join(out) + '\n'

for sig in ['__aicore__ inline void RadiusRunRange(', '__global__ __aicore__ void radius(']:
    print('==== ', sig)
    texts = {}
    for pkg in ['v2014-c3q40-il8', 'v2019-c2logn-us4clean', 'v2022-c2direct']:
        p = 'ops/radius/%s/op_kernel/radius.cpp' % pkg
        ln, t = extract_func(p, sig)
        texts[pkg] = t
        print(pkg, 'starts L%s, lines=%s' % (ln, t.count('\n') if t else None))
    if texts.get('v2014-c3q40-il8') == texts.get('v2019-c2logn-us4clean'):
        print('  v2014 == v2019 : YES')
    else:
        print('  v2014 == v2019 : NO')
    if texts.get('v2019-c2logn-us4clean') == texts.get('v2022-c2direct'):
        print('  v2019 == v2022 : YES')
    else:
        print('  v2019 == v2022 : NO')
    out = 'build/v2024_audit/%s.txt' % ('RunRange' if 'RunRange' in sig else 'entry')
    io.open(out, 'w', encoding='utf-8', newline='\n').write(texts.get('v2022-c2direct', ''))
