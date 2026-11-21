import importlib.util, os, subprocess, numpy as np
ROOT = os.getcwd()
def _load(p, n):
    s = importlib.util.spec_from_file_location(n, p); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
REF = _load(os.path.join(ROOT,'tools','radius_ref.py'),'radius_ref')
rng = np.random.default_rng(1110)
n, m, k, r = 5700, 256, 64, 100.0
gx = (rng.integers(-4,5,size=(n,2))*0.5).astype(np.float32)
gy = (rng.integers(-4,5,size=(m,2))*0.5).astype(np.float32)
c = REF._mk_case(gx, gy, r, k, [0,n], [0,m], ignore_same=False, dtype='f32')
REF.dump_case(c, 'build/research/f2/_case.txt')
res = {}
for col in ('A','B','C','E'):
    exe = 'build/research/f2/_f2_%s.exe' % col
    out = 'build/research/f2/_out/dense.%s.txt' % col
    p = subprocess.run([exe,'build/research/f2/_case.txt',out,'1','1','0','0','0'],capture_output=True,text=True,errors='replace')
    t = open(out).read().split()
    E = int(t[0]); res[col] = (t[1:1+E], t[1+E:1+2*E])
    print(col,'rc',p.returncode,'row0[:4]',t[1:5],'row1[:4]',t[1+E:5+E])
    print('  ',[l for l in p.stderr.split('\n') if l.startswith(('STAT','ST3','ST2'))])
print('A==B', res['A']==res['B'], 'C==D?', 'A==E', res['A']==res['E'])
print('E cand/H per row (first 6):', [(res['E'][0][i*64], res['E'][1][i*64], res['E'][0][i*64+1]) for i in range(6)])
