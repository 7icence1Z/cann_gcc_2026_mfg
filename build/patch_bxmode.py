import io

p = 'tools/radius_hostsim.py'
s = io.open(p, encoding='utf-8').read()

old1 = "    fullskip = os.environ.get('RADIUS_FULLSKIP', '').lower() in ('1', 'true', 'yes')"
assert s.count(old1) == 1, 'fullskip anchor'
new1 = old1 + "\n    # [v81] RADIUS_BXMODE=1: a.seg = (a.bx > 1)，与 v81 的 SetTiling 一致\n    bxmode = os.environ.get('RADIUS_BXMODE', '').lower() in ('1', 'true', 'yes')"
s = s.replace(old1, new1, 1)

old2 = ".replace('__SEG_ASSIGN__', (('a.seg = 0;' if fullskip else 'a.seg = c.ign;') if seg_on else ';')))"
assert s.count(old2) == 1, 'seg assign anchor'
new2 = ".replace('__SEG_ASSIGN__', ('a.seg = (a.bx > 1);' if bxmode else (('a.seg = 0;' if fullskip else 'a.seg = c.ign;') if seg_on else ';'))))"
s = s.replace(old2, new2, 1)

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('patched ok', len(s))
