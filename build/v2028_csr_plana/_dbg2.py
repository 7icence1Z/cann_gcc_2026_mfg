# -*- coding: utf-8 -*-
"""v2028 · 崩溃定位：不用 stderr（管道里可能丢），改成追加写文件 dbg_trace.txt。

用法: python -B build/v2028_csr_plana/_dbg2.py c4like-sparse-d2
"""
import importlib.util
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
PKG = 'v2028-csr-plana'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, '_dbg')
os.makedirs(OUTD, exist_ok=True)
TRACE = os.path.join(OUTD, 'dbg_trace.txt')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

spec2 = importlib.util.spec_from_file_location('t40', os.path.join(HERE, 'test_csr40.py'))
t40 = importlib.util.module_from_spec(spec2)
sys.argv = ['x']
spec2.loader.exec_module(t40)

DBGPRE = r'''
#include <cstdio>
static void DBG(const char *s) {
    FILE *f = std::fopen("dbg_trace.txt", "a");
    if (f) { std::fprintf(f, "%s\n", s); std::fclose(f); }
}
static void DBG2(const char *tag, long long v, long long w) {
    FILE *f = std::fopen("dbg_trace.txt", "a");
    if (f) { std::fprintf(f, "%s %lld %lld\n", tag, v, w); std::fclose(f); }
}
'''

core = ab.SIM.extract_core(KERNEL)


def ins(anchor, text, count=1):
    global core
    got = core.count(anchor)
    assert got == count, 'anchor count %d (want %d): %r' % (got, count, anchor[:60])
    core = core.replace(anchor, anchor + text)


ins('    GlobalTensor<int64_t> gO0, gO1;',
    '\n    DBG2("ENTER", (long long)a.bid, (long long)a.q0);', 1)
ins('    syncAll();                                   // #1',
    '\n    DBG2("AT1", (long long)a.bid, 0);', 1)
ins('    DataCopyPad(u.hrow, gSC[(uint32_t)C], {1u, (uint32_t)(C * 4), 0u, 0u, 0u}, padF);',
    '\n    DBG2("S3a", (long long)(u.cAcc.GetValue(0) * 1000.0f), (long long)(u.hrow.GetValue(0) * 1000.0f));', 1)
ins('    u.qOff.SetValue((uint32_t)C, run);',
    '\n    DBG2("S3c", (long long)u.qTot.GetValue(0), (long long)u.qOff.GetValue(1));', 1)
ins('    const int32_t cB = C * (int32_t)a.bid / 40, cE = C * (int32_t)(a.bid + 1) / 40;',
    '\n    DBG2("S5", (long long)cB, (long long)cE);', 1)

drv = t40.DRV
for _a, _b in [('int main(int argc, char **argv) {', '\n    DBG("MAIN start");'),
               ('    std::vector<int> okv(40, 0);', '\n    DBG("BEFORE threads");'),
               ('    int nok = 0; int64_t nqsum = 0;', '\n    DBG("JOINED");')]:
    assert drv.count(_a) == 1, _a
    drv = drv.replace(_a, _a + _b)

shim = io.open(ab.SHIM, encoding='utf-8').read()
for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
    shim = shim.replace(pat, 'static thread_local ' + pat[len('static '):])
parts = [
    '// debug build',
    DBGPRE,
    ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
    shim,
    'using namespace AscendC;',
    '#define RADIUS_HAVE_VEC 1',
    core, drv,
]
tu = os.path.join(OUTD, '_tu_dbg2.cpp')
io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
exe = os.path.join(OUTD, '_dbg2.exe')
cmd = [ab.GXX, '-O2', '-g', '-std=c++17', '-w', '-pthread', '-o', exe, tu]
p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
if p.returncode != 0:
    sys.stderr.write((p.stdout or '') + (p.stderr or ''))
    raise SystemExit('compile failed')
print('compile OK')

name = sys.argv[1] if len(sys.argv) > 1 else 'c4like-sparse-d2'
case = [c for c in t40.CASES if c[0] == name][0]
_, n, m, d, k, r, f16, ign, same, hot, hit = case
args = ['%d' % n, '%d' % m, '%d' % d, '%d' % k, '%.6f' % r,
        '%d' % f16, '%d' % ign, '%d' % same, '0', '%d' % hot]
out = os.path.join(OUTD, '_%s_dbg.bin' % name)
if os.path.exists(TRACE):
    os.remove(TRACE)
print('run:', name, args)
p = subprocess.run([exe, out] + args, capture_output=True, text=True,
                   encoding='utf-8', errors='replace', timeout=1500, cwd=OUTD)
print('exit=%d' % p.returncode)
print('stdout:', (p.stdout or '').strip()[:400])
print('stderr:', (p.stderr or '').strip()[:400])
lines = io.open(TRACE, 'r', encoding='utf-8', errors='replace').read().splitlines() \
    if os.path.exists(TRACE) else []
print('trace lines: %d' % len(lines))
from collections import Counter
c = Counter(ln.split()[0] for ln in lines if ln.strip())
print('by tag:', dict(c))
for ln in lines[:8]:
    print('  ', ln)
print('  ...')
for ln in lines[-8:]:
    print('  ', ln)
