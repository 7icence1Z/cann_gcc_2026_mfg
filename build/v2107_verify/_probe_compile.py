# -*- coding: utf-8 -*-
import importlib.util, io, os, subprocess, sys
sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'
spec = importlib.util.spec_from_file_location('ab2dt', os.path.join(ROOT,'build','research','2dtile','ab2dt.py'))
ab = importlib.util.module_from_spec(spec); spec.loader.exec_module(ab)
OUTD = os.path.join(ROOT,'build','v2107_verify','_out')
def build(kernel, drvp, tag):
    shim = io.open(ab.SHIM, encoding='utf-8').read()
    drv = io.open(drvp, encoding='utf-8').read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    parts = ['// auto ' + tag, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core, drv]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    allerr = (p.stdout or '') + (p.stderr or '')
    errs = [l for l in allerr.split('\n') if 'error:' in l]
    print(tag, 'rc=', p.returncode, 'nerr=', len(errs))
    for l in errs[:5]:
        print('    ', l[:220])
    return p.returncode
build(os.path.join(ROOT,'ops','radius','v2104-combo-c3c6-csr','op_kernel','radius.cpp'), ab.DRV, 'par_frozen')
build(os.path.join(ROOT,'ops','radius','v2107-us4-d3mask-tb8','op_kernel','radius.cpp'), ab.DRV, 'new_frozen')
build(os.path.join(ROOT,'ops','radius','v2107-us4-d3mask-tb8','op_kernel','radius.cpp'), os.path.join(ROOT,'build','v2107_verify','drv_us4.cpp'), 'new_us4')
