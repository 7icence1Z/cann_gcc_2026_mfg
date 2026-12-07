import io, re, os
t = io.open('build/research/2dtile/ab2dt.py', encoding='utf-8', newline='').read()
for k in ['SHIM =', 'DRV =', 'GXX =']:
    i = t.find(k)
    print(t[i:i+120].split('\n')[0])
m = re.search(r"DRV\s*=\s*(?:os\.path\.join\()?([^\n]+)", t)
print(m.group(0))
p = os.path.join('build/research/2dtile', 'drv2dt.cpp')
if not os.path.exists(p):
    # find file containing 'RadiusRunRange' under build/research/2dtile
    for f in os.listdir('build/research/2dtile'):
        q = os.path.join('build/research/2dtile', f)
        if os.path.isfile(q):
            try:
                s = io.open(q, encoding='utf-8', newline='').read()
            except Exception:
                continue
            if 'RadiusRunRange' in s:
                p = q
                break
print('drv =', p)
d = io.open(p, encoding='utf-8', newline='').read()
for i, l in enumerate(d.split('\n'), 1):
    if 'SMALL_US' in l or 'RadiusRunRange' in l:
        print(i, l.strip()[:130])
