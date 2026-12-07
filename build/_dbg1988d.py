import importlib.util, io, os, subprocess, sys, zlib
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath('.')
HERE = os.path.join(ROOT, 'build')
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec); spec.loader.exec_module(ab)
OUTD = os.path.join(HERE, 'research', '2dtile', '_dbg'); os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case.txt')
PKG = os.path.join(ROOT, 'ops', 'radius', 'v1988-c4c6-boost')
src = io.open(os.path.join(PKG, 'op_kernel', 'radius.cpp'), encoding='utf-8', newline='').read()
def P(fmt, args):
    return 'fprintf(stderr,"%s\\n",%s);\n' % (fmt, args)
a3 = '        if (RadiusCellRows2<DD,FP16>(a,u,0,(int)a.m,bin0,bin1,width,cuts,size0,size1)\n'
assert src.count(a3) == 1
src = src.replace(a3,
  '        bool rowsOK = RadiusCellRows2<DD,FP16>(a,u,0,(int)a.m,bin0,bin1,width,cuts,size0,size1);\n'
  + '        ' + P('[Q] bid=%d nMy=%d nc=%d m=%lld rowsOK=%d s0=%d s1=%d',
              '(int)a.bid,nMy,(int)nc,(long long)a.m,(int)rowsOK,size0,size1')
  + '        if (rowsOK\n')
a2 = '            dualDone = RadiusCellGroup2<DD,FP16>(a,u,0,0,size0,4096,size1);\n'
assert src.count(a2) == 1
src = src.replace(a2, '            ' + P('[R] bid=%d s0=%d s1=%d OK', '(int)a.bid,size0,size1') + a2)
a4 = '    printf("[G2] bid=%lld used0=%d used1=%d n0=%d n1=%d\\n",(long long)a.bid,used0,used1,nq0,nq1);\n'
if a4 in src: src = src.replace(a4, '')
a5 = '    if (used0 <= 0 || used1 <= 0) { return false; }\n'
assert src.count(a5) == 1
src = src.replace(a5, '    ' + P('[G2] bid=%d used0=%d used1=%d n0=%d n1=%d', '(int)a.bid,used0,used1,nq0,nq1') + a5)
# 记录每格候选数与 slab 轮数
a6 = '        RadiusCellLoad<DD,FP16>(u,a.x,st,len);      // ← 两个 cell **共用**这一次 DMA + Gather\n'
assert src.count(a6) == 1
src = src.replace(a6, '        ' + P('[S] bid=%d st=%d len=%d u0=%d u1=%d', '(int)a.bid,st,len,used0,used1') + a6)
dbgk = os.path.join(OUTD, 'k_dbg.cpp')
io.open(dbgk, 'w', encoding='utf-8', newline='\n').write(src)
shim = io.open(ab.SHIM, encoding='utf-8').read()
drv = io.open(ab.DRV, encoding='utf-8').read()
drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
core = ab.SIM.extract_core(dbgk)
parts = [ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim, 'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core, drv]
tu = os.path.join(OUTD, '_tu_k_dbg.cpp'); io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
exe = os.path.join(OUTD, '_k_dbg.exe')
p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu], capture_output=True, text=True, encoding='utf-8', errors='replace')
if p.returncode != 0:
    sys.stderr.write((p.stdout or '') + (p.stderr or '')); raise SystemExit('compile fail')
name, n, m, d, k, r, dt, ign, same, half = ('cells-c4like-k64', 20000, 6000, 2, 64, 6.0, 'f32', False, False, 400)
seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
_nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
o = os.path.join(OUTD, 'k_dbg.txt')
rr, ee = ab.run(exe, c, o, 40)
print('run ok', rr is not None)
for pre in ('[Q]','[R]','[G2]','[S]'):
    lines = [l for l in ee.split('\n') if l.startswith(pre)]
    print(pre, 'count', len(lines))
    for l in lines[:5]: print('   ', l)
    if len(lines) > 8:
        print('    ...')
        for l in lines[-3:]: print('   ', l)
