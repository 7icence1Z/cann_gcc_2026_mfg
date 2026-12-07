import glob, io, re
pat = re.compile(r'Cast\(\s*([A-Za-z_][\w\.\[\]]*)\s*,\s*([A-Za-z_][\w\.\[\]]*)\s*,\s*RoundMode::(CAST_\w+)')
decl = re.compile(r'LocalTensor<\s*([\w:]+)\s*>\s*(?:u\.)?(\w+)')
res = []
for f in glob.glob('ops/radius/*/op_kernel/radius.cpp'):
    txt = io.open(f, encoding='utf-8', newline='').read()
    types = {}
    # struct members: LocalTensor<T> name;   and LocalTensor<T> name = ...;  and LocalTensor<T> u.name
    for m in decl.finditer(txt):
        types.setdefault(m.group(2), set()).add(m.group(1))
    pkg = f.replace(chr(92), '/').split('/')[2]
    for i, l in enumerate(txt.split('\n')):
        s = l.split('//')[0]
        m = pat.search(s)
        if not m:
            continue
        d = m.group(1).split('.')[-1].split('[')[0]
        sr = m.group(2).split('.')[-1].split('[')[0]
        td, ts = types.get(d), types.get(sr)
        if td and ts and td == {'float'} and ts == {'int32_t'}:
            res.append((pkg, i + 1, m.group(1), m.group(2), m.group(3)))
print('float<-int32 count:', len(res))
for r in res[:30]:
    print('%-24s L%-6d %-18s <- %-18s %s' % r)
