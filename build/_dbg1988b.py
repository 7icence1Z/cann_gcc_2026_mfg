import importlib.util, io, os, subprocess, sys, zlib
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath('.')
HERE = os.path.join(ROOT, 'build')
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec); spec.loader.exec_module(ab)
OUTD = os.path.join(HERE, 'research', '2dtile', '_dbg')
name, n, m, d, k, r, dt, ign, same, half = ('cells-c4like-k64', 20000, 6000, 2, 64, 6.0, 'f32', False, False, 400)
seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
_nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
exA = os.path.join(OUTD, '_A.exe'); exB = os.path.join(OUTD, '_B.exe')
res = {}
for tag, exe in (('A', exA), ('B', exB)):
    for bn in (1, 40):
        o = os.path.join(OUTD, '%s_%d.txt' % (tag, bn))
        rr, ee = ab.run(exe, c, o, bn)
        res[(tag, bn)] = rr
        print(tag, bn, 'ok' if rr is not None else ee[:100])
for a, b in ((('A',1),('A',40)), (('B',1),('B',40)), (('A',1),('B',1)), (('A',40),('B',40))):
    x, y = res[a], res[b]
    diff = -1 if x is None or y is None else next((i for i in range(min(len(x),len(y))) if x[i]!=y[i]), -1)
    print(a, 'vs', b, 'equal' if x==y else ('diff at byte %d' % diff))
# golden
try:
    cell = ab.REF.stub_assignments(c) if hasattr(ab.REF,'stub_assignments') else None
    g = ab.REF.golden(c, cell)
    print('golden type', type(g))
except Exception as ex:
    print('golden err', ex)
