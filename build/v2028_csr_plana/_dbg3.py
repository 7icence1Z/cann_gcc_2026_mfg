# -*- coding: utf-8 -*-
"""v2028 · 每线程一份 trace + 阶段 3 查询直方图 / 阶段 5 qi / 环槽细粒度标记。

用法: python -B build/v2028_csr_plana/_dbg3.py c4like-sparse-d2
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
OUTD = os.path.join(HERE, '_dbg3')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

spec2 = importlib.util.spec_from_file_location('t40', os.path.join(HERE, 'test_csr40.py'))
t40 = importlib.util.module_from_spec(spec2)
sys.argv = ['x']
spec2.loader.exec_module(t40)

DBGPRE = r'''
#include <cstdio>
static void DBGV(const char *tag, long long bid, long long v) {
    char nm[64];
    std::snprintf(nm, sizeof nm, "dbg_%02lld.txt", bid);
    FILE *f = std::fopen(nm, "a");
    if (f) { std::fprintf(f, "%s %lld\n", tag, v); std::fclose(f); }
}
'''

core = ab.SIM.extract_core(KERNEL)


def ins(anchor, text, count=1):
    global core
    got = core.count(anchor)
    assert got == count, 'anchor count %d (want %d): %r' % (got, count, anchor[:70])
    core = core.replace(anchor, anchor + text)


ins('    GlobalTensor<int64_t> gO0, gO1;', '\n    DBGV("ENTER", (long long)a.bid, 0);', 1)
for tag in ['1', '1b', '2', '2c', '2b', '3', '4', '5']:
    for sp in (35, 36, 37, 38, 39, 40):
        a = '    syncAll();' + ' ' * sp + '// #' + tag
        if core.count(a) == 1:
            core = core.replace(a, '    DBGV("B' + tag + '", (long long)a.bid, 0);\n' + a, 1)
            break
# 阶段 5 入口：本核格的查询总数 / 起始偏移
ins('    const int32_t cB = C * (int32_t)a.bid / 40, cE = C * (int32_t)(a.bid + 1) / 40;',
    '\n    { long long _s = 0; for (int32_t _c = cB; _c < cE; ++_c) { _s += (long long)u.qTot.GetValue((uint32_t)_c); }'
    ' DBGV("QNSUM", (long long)a.bid, _s); DBGV("QOFF", (long long)a.bid, (long long)u.qOff.GetValue((uint32_t)cB)); }', 1)
ins('            const int32_t dst = u.qMy.GetValue((uint32_t)cid) + slot;',
    '\n            { DBGV("S4QC", (long long)a.bid, (long long)cid); DBGV("S4QD", (long long)a.bid, (long long)dst); }', 1)
ins('        u.qMy.SetValue((uint32_t)c, run + pre);',
    '\n        if (c == 703 || c == 7) { DBGV("PRE", (long long)a.bid, (long long)(c * 100000 + pre)); }', 1)
ins('        const int32_t qn = u.qOff.GetValue((uint32_t)(c + 1)) - u.qOff.GetValue((uint32_t)c);',
    '\n        { DBGV("CELL", (long long)a.bid, (long long)c); DBGV("QN", (long long)a.bid, (long long)qn);'
    ' DBGV("QOFFC", (long long)a.bid, (long long)u.qOff.GetValue((uint32_t)c)); }', 1)
ins('                const int32_t qbase = u.qOff.GetValue((uint32_t)c) + qp;',
    '\n                DBGV("QB", (long long)a.bid, (long long)qbase);', 3)
ins('                    const float qx = u.qcb.GetValue((uint32_t)q);',
    '\n                    DBGV("QQ", (long long)a.bid, (long long)q);', 2)
# 每查询：qi 与 slot / cnt
ins('                    const int64_t slot = qi * kk;',
    '\n                    DBGV("QI", (long long)a.bid, (long long)qi);', 3)
ins('                    pCN[(uint32_t)qi] = (float)(int32_t)cnt;',
    '\n                    DBGV("CNT", (long long)a.bid, (long long)cnt);', 2)
# 环节细粒度
ins('                        const int32_t sid = nit % rD;',
    '\n                        DBGV("R1", (long long)a.bid, (long long)sid);', 1)
ins('                        Cast(u.ring64[(uint32_t)(sid * kk8)], u.row32, RoundMode::CAST_NONE, kk8);',
    '\n                        DBGV("R2", (long long)a.bid, (long long)(sid * kk8));', 1)
ins('                        DataCopyPad(gO1[(uint32_t)slot], u.ring64[(uint32_t)(sid * kk8)], {1u, (uint32_t)(kk8 * 8), 0u, 0u, 0u});',
    '\n                        DBGV("R3", (long long)a.bid, (long long)slot);', 1)

ins_old = '    PipeBarrier<PIPE_ALL>();\n    return true;\n}'
_pos = core.rfind(ins_old)
assert _pos > 0, core.count(ins_old)
core = core[: _pos] + '    PipeBarrier<PIPE_ALL>();\n    DBGV("PRE_DONE", (long long)a.bid, 0);\n    return true;\n}' + core[_pos + len(ins_old):]

drv = t40.DRV
shim = io.open(ab.SHIM, encoding='utf-8').read()
for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
    shim = shim.replace(pat, 'static thread_local ' + pat[len('static '):])
parts = [
    '// debug build', DBGPRE,
    ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
    'using namespace AscendC;',
    '#define RADIUS_HAVE_VEC 1',
    core, drv,
]
tu = os.path.join(OUTD, '_tu_dbg3.cpp')
io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
exe = os.path.join(OUTD, '_dbg3.exe')
p = subprocess.run([ab.GXX, '-O2', '-g', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
if p.returncode != 0:
    sys.stderr.write((p.stdout or '') + (p.stderr or ''))
    raise SystemExit('compile failed')
print('compile OK')

name = sys.argv[1] if len(sys.argv) > 1 else 'c4like-sparse-d2'
case = [c for c in t40.CASES if c[0] == name][0]
_, n, m, d, k, r, f16, ign, same, hot, hit = case
args = ['%d' % n, '%d' % m, '%d' % d, '%d' % k, '%.6f' % r,
        '%d' % f16, '%d' % ign, '%d' % same, '0', '%d' % hot]
out = os.path.join(OUTD, '_%s.bin' % name)
for fn in os.listdir(OUTD):
    if fn.startswith('dbg_') and fn.endswith('.txt'):
        os.remove(os.path.join(OUTD, fn))
print('run:', name, args)
p = subprocess.run([exe, out] + args, capture_output=True, text=True,
                   encoding='utf-8', errors='replace', timeout=1500, cwd=OUTD)
print('exit=%d' % p.returncode)
print('stdout:', (p.stdout or '').strip()[:300])

tot_qn = 0
for bid in range(40):
    fn = os.path.join(OUTD, 'dbg_%02d.txt' % bid)
    if not os.path.exists(fn):
        print('bid %2d: <no file>' % bid)
        continue
    L = [x for x in io.open(fn, encoding='utf-8', errors='replace').read().splitlines() if x.strip()]
    tags = []
    for x in L:
        t = x.split()[0]
        if not tags or tags[-1] != t:
            tags.append(t)
    qn = [x for x in L if x.startswith('QNSUM')]
    qoff = [x for x in L if x.startswith('QOFF')]
    qi = [int(x.split()[1]) for x in L if x.startswith('QI ')]
    if qn:
        tot_qn += int(qn[0].split()[1])
    print('bid %2d: %s | QN=%s QOFF=%s QImax=%s QImin=%s' % (
        bid, ' '.join(tags),
        qn[0].split()[1] if qn else '-', qoff[0].split()[1] if qoff else '-',
        max(qi) if qi else '-', min(qi) if qi else '-'))
print('sum QNSUM = %d (m=%d)' % (tot_qn, m))

# ---- 离线核对查询池覆盖：每核 S4Q 写点 vs 每格 qOff 区间 ----
writes = {}
for bid in range(40):
    fn = os.path.join(OUTD, 'dbg_%02d.txt' % bid)
    if not os.path.exists(fn):
        continue
    L = [x.split() for x in io.open(fn, encoding='utf-8', errors='replace').read().splitlines() if x.strip()]
    for i in range(len(L) - 1):
        if L[i][0] == 'S4QC' and L[i + 1][0] == 'S4QD':
            writes.setdefault(int(L[i][1]), []).append(int(L[i + 1][1]))
print('total S4Q writes = %d (m=%d)' % (sum(len(v) for v in writes.values()), m))
dup = {c: v for c, v in writes.items() if len(set(v)) != len(v)}
print('cells with duplicate dst:', len(dup), list(dup.items())[:5])
alld = sorted(x for v in writes.values() for x in v)
print('dst range: %s .. %s, distinct=%d' % (alld[0] if alld else '-', alld[-1] if alld else '-', len(set(alld))))
for c, v in list(dup.items())[:5]:
    who = [(b, w) for b, w in writes.items() if c in w]
    print('  cell %d dsts %s from cores %s' % (c, v, sorted(who)))
# PRE 行：每核在 cell 703 / 7 的 pre
for bid in range(40):
    fn = os.path.join(OUTD, 'dbg_%02d.txt' % bid)
    if not os.path.exists(fn):
        continue
    L = [x.split() for x in io.open(fn, encoding='utf-8', errors='replace').read().splitlines() if x.strip()]
    pr = [int(L[i + 1][1]) for i in range(len(L) - 1) if L[i][0] == 'PRE']
    print('bid %2d PRE %s' % (bid, pr))


