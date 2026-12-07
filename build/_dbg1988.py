import importlib.util, io, os, subprocess, sys, zlib
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath('.')
HERE = os.path.join(ROOT, 'build')
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec); spec.loader.exec_module(ab)
PKG = os.path.join(ROOT, 'ops', 'radius', 'v1988-c4c6-boost')
KERNEL = os.path.join(PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, 'research', '2dtile', '_dbg')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case.txt')

def compose(vec, tag):
    shim = io.open(ab.SHIM, encoding='utf-8').read()
    drv = io.open(ab.DRV, encoding='utf-8').read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    parts = [ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
             'using namespace AscendC;',
             '#define RADIUS_HAVE_VEC 1' if vec else '',
             core, drv]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or '')); raise SystemExit('compile fail ' + tag)
    return exe

name, n, m, d, k, r, dt, ign, same, half = ('cells-c4like-k64', 20000, 6000, 2, 64, 6.0, 'f32', False, False, 400)
seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
_nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
exA = compose(False, 'A'); exB = compose(True, 'B')
oA = os.path.join(OUTD, 'A.txt'); oB = os.path.join(OUTD, 'B.txt')
rA, eA = ab.run(exA, c, oA, 40)
rB, eB = ab.run(exB, c, oB, 40)
print('runA', rA is not None, eA[:200])
print('runB', rB is not None, eB[:400])
tA = rA.split(); tB = rB.split()
print('tokens', len(tA), len(tB))
E = int(tA[0]); print('E', E, 'm*k', m*k)
bad = [i for i in range(1, len(tA)) if tA[i] != tB[i]]
print('diff tokens', len(bad))
for i in bad[:12]:
    slot = i-1
    print('  idx', slot, 'plane', 0 if slot < E else 1, 'query', (slot % E)//k, 'j', (slot % E) % k, 'A', tA[i], 'B', tB[i])
qs = sorted({( (i-1) % E)//k for i in bad })
print('bad queries', len(qs), qs[:20])
print('bad queries range', qs[0] if qs else None, qs[-1] if qs else None)
