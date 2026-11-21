import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import f2ab
f2ab.KERN['X'] = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_dbgc.cpp')
f2ab.PKG['X'] = ('', False, ['F2_COUNT 1'])
f2ab.EXE.clear()
ex = f2ab.exe_for('X')
nm, meta, c = f2ab.case_of('bnd-n2048-m33-k64', 2048, 33, 2, 64, 6.0, seed=7)
raw, err = f2ab.run(ex, c, os.path.join(f2ab.OUTD, 'x8.X.txt'))
t = raw.split(); E = int(t[0]); o0 = [int(x) for x in t[1:1+E]]; o1 = [int(x) for x in t[1+E:1+2*E]]
print('o0[0:4]', o0[:4], 'o1[0:4]', o1[:4])
print('\n'.join([l for l in (err or '').split('\n') if 'DBGPROBE' in l][:4]))
print('total DBGPROBE lines', sum(1 for l in (err or '').split('\n') if 'DBGPROBE' in l))
