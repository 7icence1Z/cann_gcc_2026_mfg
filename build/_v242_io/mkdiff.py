import io, os, difflib, sys

BASE = 'ops/radius/v218-wrapscan'
SRCS = ['v235-bxfallback', 'v236-dgeneric', 'v241-bf16']
FILES = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']

def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()

out = []
for s in SRCS:
    for f in FILES:
        a = rd(os.path.join(BASE, f))
        b = rd(os.path.join('ops/radius', s, f))
        if a == b:
            out.append('### %s :: %s  -> NO CHANGE' % (s, f))
            continue
        al = a.split('\n')
        bl = b.split('\n')
        d = list(difflib.unified_diff(al, bl, fromfile='v218/'+f, tofile=s+'/'+f, lineterm='', n=3))
        out.append('### %s :: %s  -> %d diff-lines' % (s, f, len(d)))
        out.extend(d)
        out.append('')

with io.open('build/_v242_io/hunks.txt', 'w', encoding='utf-8', newline='\n') as f:
    f.write('\n'.join(out))
print('wrote', len(out), 'lines')
