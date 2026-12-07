# -*- coding: utf-8 -*-
"""kdiff.py -- objective, function-annotated diff between two *submitted* kernels.

The platform API hands back the exact kernel source that was uploaded for each sid, so
this is the only diff that is guaranteed to describe what actually ran.

  python -X utf8 -B build\\research\\mining\\kdiff.py <sidA> <sidB> [--full]
"""
import difflib, json, os, re, sys

ROOT = r'D:\cann_gcc_2026_mfg'
MIN = os.path.join(ROOT, 'build', 'research', 'mining')


def load_sid(sid):
    live = json.load(open(os.path.join(MIN, 'live_shots.json'), encoding='utf-8'))
    h = live[sid]['files']['kernel_cpp']
    p = os.path.join(MIN, 'submitted', h + '.cpp')
    return p, open(p, encoding='utf-8').read().split('\n')


FUN = re.compile(r'^(?:template\s*<.*>\s*)?(?:__aicore__\s+)?(?:inline\s+)?[\w:<>,\s\*&]+?\b(\w+)\s*\([^;]*$')


def funcmap(lines):
    """line index (0-based) -> enclosing function name (best effort)."""
    cur = ['<top>']
    out = []
    depth = 0
    for l in lines:
        s = l.strip()
        m = re.match(r'^(?:template\s*<.*>)?\s*(?:__aicore__\s+)?(?:inline\s+)?'
                     r'(?:[\w:<>]+\s+)+?\**(\w+)\s*\(', l)
        if m and depth == 0 and not s.startswith('//'):
            cur = [m.group(1)]
        if s.startswith('struct ') or s.startswith('#'):
            if s.startswith('struct '):
                cur = [s.split()[1].strip('{')]
        out.append(cur[0])
        depth += l.count('{') - l.count('}')
        if depth <= 0:
            depth = 0
    return out


def main():
    a, b = sys.argv[1], sys.argv[2]
    pa, la = load_sid(a)
    pb, lb = load_sid(b)
    fa, fb = funcmap(la), funcmap(lb)
    sm = difflib.SequenceMatcher(None, la, lb, autojunk=False)
    print('A = %s  (%d lines)' % (os.path.basename(pa), len(la)))
    print('B = %s  (%d lines)' % (os.path.basename(pb), len(lb)))
    opcodes = sm.get_opcodes()
    nchg = sum(1 for t, *_ in opcodes if t != 'equal')
    print('changed hunks: %d   similarity ratio %.4f' % (nchg, sm.ratio()))
    tot = 0
    for t, i1, i2, j1, j2 in opcodes:
        if t == 'equal':
            continue
        fn = fb[j1] if j1 < len(fb) else '<end>'
        tot += max(i2 - i1, j2 - j1)
        print('\n=== %s  A[%d:%d] B[%d:%d]  in %s' % (t, i1 + 1, i2, j1 + 1, j2, fn))
        for l in la[i1:i2][:40]:
            print('  - %s' % l[:150])
        for l in lb[j1:j2][:40]:
            print('  + %s' % l[:150])
    print('\nchanged lines total (max of the two sides): %d' % tot)


if __name__ == '__main__':
    main()

