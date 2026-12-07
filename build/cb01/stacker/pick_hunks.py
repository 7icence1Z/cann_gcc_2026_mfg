# -*- coding: utf-8 -*-
"""Extract selected hunks from a unified diff file into a UTF-8 report."""
import io, sys, os

def read(f):
    return io.open(f, encoding='utf-8', newline='').read().split('\n')

def hunks(f, idxs):
    lines = read(f)
    cur = -1
    out = []
    for l in lines:
        if l.startswith('@@'):
            cur += 1
            if cur in idxs:
                out.append('\n%% hunk %d' % cur)
        if cur in idxs:
            out.append(l)
    return out

def main():
    # argv: outfile  then  spec "diff:hunk,hunk" ...
    out = sys.argv[1]
    buf = []
    for spec in sys.argv[2:]:
        f, idxs = spec.split(':')
        s = set(int(x) for x in idxs.split(',') ) if idxs else set()
        buf.append('=' * 100)
        buf.append('## ' + os.path.basename(f) + '  hunks ' + idxs)
        buf.extend(hunks(f, s))
    io.open(out, 'w', encoding='utf-8', newline='\n').write('\n'.join(buf) + '\n')
    print('wrote', out, len(buf), 'lines')

main()
