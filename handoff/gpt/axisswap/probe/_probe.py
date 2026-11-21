import importlib.util, io, os, subprocess, sys
HERE = os.path.abspath('build')
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec); spec.loader.exec_module(ab)
shim = io.open(ab.SHIM, encoding='utf-8').read()
CASES = {
 'A_float_ok': '''
void probe() { LocalTensor<float> a,b,c; a=LocalTensor<float>(TPosition::VECCALC,0,2048);
  b=LocalTensor<float>(TPosition::VECCALC,8192,2048); c=LocalTensor<float>(TPosition::VECCALC,16384,2048);
  Add(c,a,b,2048u); Sub(c,a,b,2048u); Mul(c,a,b,2048u);
  LocalTensor<uint8_t> mk(TPosition::VECCALC,32768,2048); CompareScalar(mk,a,1.0f,CMPMODE::LE,2048u); }
''',
 'B_half_arith': '''
void probe() { LocalTensor<half> a,b,c; a=LocalTensor<half>(TPosition::VECCALC,0,2048);
  b=LocalTensor<half>(TPosition::VECCALC,4096,2048); c=LocalTensor<half>(TPosition::VECCALC,8192,2048);
  Add(c,a,b,2048u); }
''',
 'C_half_cmp': '''
void probe() { LocalTensor<half> a(TPosition::VECCALC,0,2048);
  LocalTensor<uint8_t> mk(TPosition::VECCALC,4096,2048);
  half s; s.bits=0; CompareScalar(mk,a,s,CMPMODE::LE,2048u); }
''',
 'D_cast_half': '''
void probe() { LocalTensor<float> a(TPosition::VECCALC,0,2048); LocalTensor<half> h(TPosition::VECCALC,8192,2048);
  Cast(h,a,RoundMode::CAST_RINT,2048); Cast(a,h,RoundMode::CAST_NONE,2048); }
''',
}
outd = os.path.join(HERE,'research','2dtile','_suite'); os.makedirs(outd, exist_ok=True)
for name, code in CASES.items():
    parts = [ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim, 'using namespace AscendC;', code]
    tu = os.path.join(outd, '_probe_%s.cpp' % name)
    io.open(tu,'w',encoding='utf-8',newline='\n').write('\n'.join(parts))
    p = subprocess.run([ab.GXX,'-O2','-std=c++17','-w','-c','-o',tu+'.o',tu],capture_output=True,text=True,encoding='utf-8',errors='replace')
    errs = [l for l in (p.stdout+p.stderr).split('\n') if 'error' in l]
    print('%-14s rc=%d  %s' % (name, p.returncode, (errs[0][:150] if errs else 'OK')))
