import io, os, sys, zlib

sys.path.insert(0, r'D:\cann_gcc_2026_mfg\build\v2202_suite')
sys.path.insert(0, r'D:\cann_gcc_2026_mfg\build\research\2dtile')
import ab2dt as ab
import run_suite as rs

PKG = 'v2291-c5-flatq3'
CORE = os.path.join(r'D:\cann_gcc_2026_mfg\ops\radius', PKG, 'op_kernel', 'radius.cpp')

drv = io.open(ab.DRV, encoding='utf-8').read()
drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
for old, new in rs.DRVFIX:
    assert drv.count(old) == 1, old[:50]
    drv = drv.replace(old, new)
core = ab.SIM.extract_core(CORE)
for old, new in rs.INJ:
    assert core.count(old) == 1, old[:50]
    core = core.replace(old, new)

INS = [
    ('    WholeReduceMax(t2[128u], mx, (uint64_t)64, (uint8_t)1, 1, 1, 8);',
     '    {   float mxs = -3.402823466e38f, mns = 3.402823466e38f;\n'
     '        for (int32_t t = 0; t < 64; ++t) {\n'
     '            const float v = mx.GetValue((uint32_t)t); if (v > mxs) { mxs = v; }\n'
     '            const float w = mn.GetValue((uint32_t)t); if (w < mns) { mns = w; } }\n'
     '        fprintf(stderr, "[DBG6] bid=%d mx0=%.7g mn0=%.7g mxs=%.7g mns=%.7g\\n",\n'
     '                (int)bid, (double)mx.GetValue(0u), (double)mn.GetValue(0u),\n'
     '                (double)mxs, (double)mns); }\n'
     '    WholeReduceMax(t2[128u], mx, (uint64_t)64, (uint8_t)1, 1, 1, 8);'),
    ('    if (!(sp > 0.0f) || !(sp < 3.402823466e38f)) { return false; }',
     '    fprintf(stderr, "[DBG1] bid=%d xlo=%.7g xhi=%.7g sp=%.7g\\n", (int)bid, (double)xlo, (double)xhi, (double)sp);\n'
     '    if (!(sp > 0.0f) || !(sp < 3.402823466e38f)) { return false; }'),
    ('    GlobalTensor<int64_t> g0, g1;',
     '    fprintf(stderr, "[DBG2] bid=%d nRes=%d fall=%d\\n", (int)bid, (int)nRes, (int)fall);\n'
     '    GlobalTensor<int64_t> g0, g1;'),
    ('        const int32_t nq = (int32_t)cq;',
     '        const int32_t nq = (int32_t)cq;\n'
     '        {   int32_t nm = 0;\n'
     '            for (int32_t t = 0; t < ln; ++t) { const float v = xf.GetValue((uint32_t)t);\n'
     '                if (v >= ql1[0] && v <= qh1[0]) { ++nm; } }\n'
     '            fprintf(stderr, "[DBG5] bid=%d qb=%d nm=%d nq=%d x0=%.7g x3=%.7g slo=%.7g nxt=%.7g\\n",\n'
     '                    (int)bid, (int)qb, (int)nm, (int)nq, (double)xf.GetValue(0u),\n'
     '                    (double)xf.GetValue(3u), (double)ql1[0], (double)qh1[0]); }\n'
     '        fprintf(stderr, "[DBG3] bid=%d qb=%d ln=%d nq=%d qi=%d,%d,%d\\n", (int)bid, (int)qb, (int)ln, (int)nq,\n'
     '                (nq > 0) ? (int)ql.GetValue((uint32_t)0) : -1, (nq > 1) ? (int)ql.GetValue((uint32_t)1) : -1,\n'
     '                (nq > 2) ? (int)ql.GetValue((uint32_t)2) : -1);'),
]
for old, new in INS:
    assert core.count(old) == 1, 'DBG anchor hit %d: %s' % (core.count(old), old[:60])
    core = core.replace(old, new)

parts = [
    '// dbg tu',
    '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
    rs.DECL,
    ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
    '#define V2202_SHIM_INLINED 1',
    rs.SHIMBASE, rs.SHIMTXT,
    'using namespace AscendC;',
    '#define RADIUS_HAVE_VEC 1',
    core,
    rs.RUNTIME,
    drv + rs.DUMP,
]
OUTD = os.path.join(r'D:\cann_gcc_2026_mfg\build\v2291_dbg')
os.makedirs(OUTD, exist_ok=True)
tu = os.path.join(OUTD, '_tu.cpp')
exe = os.path.join(OUTD, '_dbg.exe')
io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
import subprocess
p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
if p.returncode != 0:
    sys.stderr.write((p.stdout or '') + (p.stderr or '')[-4000:])
    raise SystemExit('compile fail')

name, n, m, d, k, r, dt, ign, same, hf, bx, by = (
    'csr-c5-d3k64-f16', 4096, 1280, 3, 64, 6.0, 'f16', 0, False, 400, 1, 1)
cs = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                nohit=False, same=same, bx=bx, by=by, half=hf)
c = cs[1]
raw, err = ab.run(exe, c, os.path.join(OUTD, '_out.txt'), 40)
lines = [l for l in (err or '').split('\n') if l.startswith('[DBG')]
d1 = [l for l in lines if l.startswith('[DBG1]')]
d2 = [l for l in lines if l.startswith('[DBG2]')]
d3 = [l for l in lines if l.startswith('[DBG3]')]
print('DBG1 lines=%d' % len(d1))
for l in d1[:3]:
    print('  ' + l)
print('DBG2 lines=%d' % len(d2))
for l in d2[:6]:
    print('  ' + l)
print('DBG3 lines=%d' % len(d3))
for l in d3[:12]:
    print('  ' + l)
tot = 0
for l in d3:
    tot += int(l.split('nq=')[1].split()[0])
print('SUM nq over all cores/batches = %d  (m=%d)' % (tot, m))
import numpy as np
qx = np.asarray(c.y, dtype=np.float32)[:, 0]
slo = -87.5
nxt = 200.0
sp = (nxt - slo) * 0.025
b = np.floor((qx - slo) / sp).astype(np.int64)
b = np.clip(b, 0, 39)
cnt = np.bincount(b, minlength=40)
print('py slab hist: min=%d max=%d sum=%d' % (cnt.min(), cnt.max(), cnt.sum()))
for bid_ in (0, 1, 2, 4):
    n0 = int(((b == bid_) & (np.arange(len(qx)) < 512)).sum())
    n1 = int(((b == bid_) & (np.arange(len(qx)) >= 512) & (np.arange(len(qx)) < 1024)).sum())
    n2 = int(((b == bid_) & (np.arange(len(qx)) >= 1024)).sum())
    print('  py bid=%d batches %d/%d/%d total %d' % (bid_, n0, n1, n2, cnt[bid_]))
print('py qx[0..3] = %s  min=%.7g max=%.7g' % (qx[:4], qx.min(), qx.max()))
for l in d1[:2]:
    print('  ' + l)
d5 = [l for l in lines if l.startswith('[DBG5]')]
print('DBG5 lines=%d' % len(d5))
d6 = [l for l in lines if l.startswith('[DBG6]')]
print('DBG6 lines=%d' % len(d6))
for l in d6[:4]:
    print('  ' + l)
for l in d5[:8]:
    print('  ' + l)
for l in d3[:6]:
    print('  ' + l)
if raw is not None:
    ok, msg, det = rs.cmp_gold(raw, c)
    print('GOLD %s %s %s' % (ok, msg, det[:300]))
else:
    print('RUN FAIL')
