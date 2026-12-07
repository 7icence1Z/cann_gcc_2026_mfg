import io, difflib, sys, re

BASE = 'ops/radius/'

def rd(v, f='op_kernel/radius.cpp'):
    return io.open(BASE + v + '/' + f, encoding='utf-8', newline='').read().split('\n')

def diff(a, b, out):
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag != 'equal':
            out.append('### %s A[%d:%d] B[%d:%d]' % (tag, i1 + 1, i2, j1 + 1, j2))
            for x in a[i1:i2]:
                out.append('  - ' + x)
            for x in b[j1:j2]:
                out.append('  + ' + x)

def func(lines, name):
    """return (start,end) 1-based inclusive of function body by brace counting"""
    st = None
    for i, l in enumerate(lines):
        if re.search(r'\b' + name + r'\s*\(', l) and ('inline' in l or '__aicore__' in l or 'template' in l):
            st = i
            break
    if st is None:
        return None
    depth = 0
    seen = False
    for i in range(st, len(lines)):
        depth += lines[i].count('{') - lines[i].count('}')
        if '{' in lines[i]:
            seen = True
        if seen and depth == 0:
            return (st + 1, i + 1)
    return (st + 1, len(lines))

if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'diff':
        a, b, f = sys.argv[2], sys.argv[3], sys.argv[4]
        out = []
        diff(rd(a, f), rd(b, f), out)
        io.open(sys.argv[5], 'w', encoding='utf-8', newline='').write('\n'.join(out))
        print('wrote', sys.argv[5], len(out), 'lines')
    elif cmd == 'func':
        v, name, f = sys.argv[2], sys.argv[3], sys.argv[4]
        lines = rd(v, f)
        r = func(lines, name)
        print(v, name, r)
        io.open(sys.argv[5], 'w', encoding='utf-8', newline='').write('\n'.join(
            '%4d| %s' % (i + 1, lines[i]) for i in range(r[0] - 1, r[1])))
