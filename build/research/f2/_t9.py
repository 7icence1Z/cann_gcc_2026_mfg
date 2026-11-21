import os, sys, io
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import f2ab
f2ab.KERN['X'] = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_dbgc.cpp')
f2ab.PKG['X'] = ('', False, [])
f2ab.EXE.clear()
ex = f2ab.exe_for('X')
nm, meta, c = f2ab.case_of('bnd-n2048-m33-k64', 2048, 33, 2, 64, 6.0, seed=7)
raw, err = f2ab.run(ex, c, os.path.join(f2ab.OUTD, 'x9.X.txt'))
lines = (err or '').split('\n')
print('stderr lines', len(lines))
for l in lines[-14:]:
    print(repr(l[:120]))
