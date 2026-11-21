import importlib.util, os, subprocess, numpy as np
ROOT = os.getcwd()
def _load(p, n):
    s = importlib.util.spec_from_file_location(n, p); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
REF = _load(os.path.join(ROOT,'tools','radius_ref.py'),'radius_ref')
rng = np.random.default_rng(7)
n, m, k, r = 300, 8, 64, 20.0
gx = (rng.integers(-100,101,size=(n,2))*0.5).astype(np.float32)
gy = (rng.integers(-100,101,size=(m,2))*0.5).astype(np.float32)
c = REF._mk_case(gx, gy, r, k, [0,n], [0,m], ignore_same=False, dtype='f32')
REF.dump_case(c, 'build/research/f2/_case.txt')
for col in ('B','E'):
    exe = 'build/research/f2/_f2_%s.exe' % col
    out = 'build/research/f2/_out/small.%s.txt' % col
    p = subprocess.run([exe,'build/research/f2/_case.txt',out,'1','1','0','0','0'],capture_output=True,text=True,errors='replace')
    t = open(out).read().split()
    E = int(t[0]); o0 = t[1:1+E]
    print(col, 'rc', p.returncode, 'E', E, 'row0[:6]', o0[:6], '| cand/H/moves if probe:', o0[0:2])
    print('   ', [l for l in p.stderr.split('\n') if l.startswith('STAT') or l.startswith('ST3')])
