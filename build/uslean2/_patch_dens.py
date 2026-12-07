import io, sys

p = r'build\uslean2\harness_uslean32.py'
s = io.open(p, encoding='utf-8').read()

a = 'def matrix(only=None, quick=False):'
b = 'def matrix(only=None, quick=False, dens=False):'
assert s.count(a) == 1
s = s.replace(a, b, 1)

a2 = '    cases = matrix(only, quick)'
b2 = '    cases = matrix(only, quick, dens=DENS)'
assert s.count(a2) == 1, s.count(a2)
s = s.replace(a2, b2, 1)

a3 = "thinbig = '--thinbig' in argv"
b3 = "thinbig = '--thinbig' in argv\nDENS = '--dens' in argv"
assert s.count(a3) == 1
s = s.replace(a3, b3, 1)

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('patched ok; lines =', s.count('\n') + 1)
