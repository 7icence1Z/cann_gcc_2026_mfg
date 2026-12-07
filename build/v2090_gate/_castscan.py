import glob, io, re, sys
pat = re.compile(r'Cast\(\s*([A-Za-z_][\w\.\[\]]*)\s*,\s*([A-Za-z_][\w\.\[\]]*)\s*,\s*RoundMode::(CAST_\w+)')
hits = []
for f in glob.glob('ops/radius/*/op_kernel/radius.cpp'):
    for i, l in enumerate(io.open(f, encoding='utf-8', newline='').read().split('\n')):
        s = l.split('//')[0]
        m = pat.search(s)
        if m and re.search(r'i32|I32|idx|ind|Int|int', m.group(2)):
            hits.append((f.replace(chr(92), '/').split('/')[2], i + 1, m.group(1), m.group(2), m.group(3)))
print('total', len(hits))
seen = {}
for h in hits:
    k = (h[0], h[2], h[3])
    if k in seen:
        continue
    seen[k] = 1
    print('%-24s L%-6d %-16s <- %-18s %s' % h)
