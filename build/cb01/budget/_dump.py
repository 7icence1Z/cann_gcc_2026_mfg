import io, re, sys
p = 'build/shotlog.tsv'
txt = io.open(p, encoding='utf-8', newline='').read()
lines = txt.split('\n')
out = []
for l in lines:
    out.append(l)
io.open('build/cb01/budget/_shotlog_dump.txt', 'w', encoding='utf-8', newline='\n').write('\n'.join(out))
print('lines', len(lines))

# grep for keywords in shotlog
kw = ['nruler', 'pchunk', 'bd1probe', 'nullprobe', 'nseg', 'blk', 'nq', 'hits', 'm=', 'n=']
for k in kw:
    hits = [i for i, l in enumerate(lines) if k in l]
    print('KW', k, 'hits', len(hits))
