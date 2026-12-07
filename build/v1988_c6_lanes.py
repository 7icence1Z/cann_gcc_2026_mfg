# -*- coding: utf-8 -*-
"""c6 早退阶梯的**执行器用量**插桩：每用例量「每查询掩码 lane 数 / 掩码 op 条数 / 命中档分布」。

用途：给 v1988 的改动 B（`RadiusUbDirect` 阶梯 512/2048 → 256/1024/2048 + 慢路 4×512 → 2048）
一个**可复核的机制读数**（不是时间读数 —— 本机没有 NPU）。同一脚本对父包 v1987 与子包 v1988
各跑一遍，`L/Q`（每查询 lane）与 `S/Q`（每查询 `RadiusUbScan`/512-chunk op 条数）就是机制差。

用法： python -B build/v1988_c6_lanes.py <包名>
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath('.')
OUTD = os.path.join(ROOT, 'build', 'v1988_c6_lanes')
os.makedirs(OUTD, exist_ok=True)
DRV_DIR = os.path.join(ROOT, 'build', 'v1978_all8')
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v1988-c4c6-boost'
GXX = r'C:\mingw64\bin\g++.exe'

spec = importlib.util.spec_from_file_location('ab', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
REF = ab.REF

KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
CASES = [
    ('c6-k10-sparse-hit', 6000, 12288, 2, 10, 0.25, 'f32', False, False, 10, 0, 'A', 0),
    ('c6-k10-dense-cap',  6000, 4096,  2, 10, 1.20, 'f32', False, False, 10, 0, 'A', 0),
    ('c6-k7-m333-hit',    4097, 333,   2, 7,  0.50, 'f32', False, False, 10, 0, 'B', 0),
    ('c6-k15-m500-hit',   5000, 500,   2, 15, 0.45, 'f32', False, False, 10, 0, 'A', 0),
    ('c6-k20-n8192-hit',  8192, 600,   2, 20, 0.40, 'f32', False, False, 10, 0, 'A', 0),
    ('c4-ign-k32-hit',    4096, 4096,  2, 32, 0.40, 'f32', True,  True,  10, 0, 'A', 0),
]

DUMP = ('static long long gL=0,gS=0,gT0=0,gT1=0,gT2=0,gSL=0,gQ=0;\n'
        'struct VDump { ~VDump(){ fprintf(stderr,"[C] L=%lld S=%lld T0=%lld T1=%lld T2=%lld SL=%lld Q=%lld\\n",'
        'gL,gS,gT0,gT1,gT2,gSL,gQ);} };\n'
        'static VDump g_vdump;\n')


def patch(src):
    out = src
    if 'RadiusUbScan' in out:          # v1988 形态

        a = '    RadiusUbScan(d2, tt, c0, c1, mk, (uint32_t)uof, (uint32_t)cnt, yy0, yy1, a.r2);'
        raise SystemExit('v1988 RadiusUbScan body 定位消失，请检查')
    return out


def patch1988(src):
    out = src
    # 计数：扫一条 RadiusUbScan 就累加它实际算的 lane 数
    i = out.index('__aicore__ inline void RadiusUbScan(')
    j = out.index('{', out.index(')', i))
    out = out[:j + 1] + '\n    gL += (long long)cnt; ++gS;\n' + out[j + 1:]
    a = 'if (tmp1.GetValue((uint32_t)(kk32 - 1)) >= 0) { fast = 1; break; }'
    assert out.count(a) == 1
    out = out.replace(a, ('if (tmp1.GetValue((uint32_t)(kk32 - 1)) >= 0) { fast = 1; '
                          '(tier==0?++gT0:(tier==1?++gT1:++gT2)); break; }'))
    b = '                Duplicate(rowI[rof], (int32_t)-1, (uint32_t)kpad);\n'
    assert out.count(b) == 1
    out = out.replace(b, '                ++gSL;\n' + b)
    c = '            const int64_t qi = qg + qq;\n            const float yy0 = yi.GetValue((uint32_t)(qq * DD));'
    assert out.count(c) == 1
    out = out.replace(c, '            const int64_t qi = qg + qq;\n            ++gQ;\n'
                         '            const float yy0 = yi.GetValue((uint32_t)(qq * DD));')
    return out


def patch1987(src):
    out = src
    a = '                    ++nmask;\n'
    assert out.count(a) == 2, out.count(a)
    out = out.replace(a, '                    ++nmask; gL += 512; ++gS;\n')
    b = 'if (tmp1.GetValue((uint32_t)(kk32 - 1)) >= 0) { fast = 1; break; }'
    assert out.count(b) == 1
    out = out.replace(b, 'if (tmp1.GetValue((uint32_t)(kk32 - 1)) >= 0) { fast = 1; '
                         '(rg==0?++gT0:++gT1); break; }')
    c = '                Duplicate(rowI[rof], (int32_t)-1, (uint32_t)kpad);\n'
    assert out.count(c) == 1, out.count(c)
    out = out.replace(c, '                ++gSL;\n' + c)
    d = '            const int64_t qi = qg + qq;\n            const float yy0 = yi.GetValue((uint32_t)(qq * DD));'
    assert out.count(d) == 1
    out = out.replace(d, '            const int64_t qi = qg + qq;\n            ++gQ;\n'
                         '            const float yy0 = yi.GetValue((uint32_t)(qq * DD));')
    return out


with io.open(os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h'), encoding='utf-8') as f:
    shim = f.read()
with io.open(KERNEL, encoding='utf-8', newline='') as f:
    ksrc = f.read().replace('HardEvent::MTE2_S', 'HardEvent::MTE2_V')
kpatched = patch1988(ksrc) if 'RadiusUbScan(' in ksrc else patch1987(ksrc)
kpath = os.path.join(OUTD, '_k_%s.cpp' % PKG)
io.open(kpath, 'w', encoding='utf-8', newline='\n').write(kpatched)
drv = os.path.join(DRV_DIR, 'drv1978.cpp')
tu = os.path.join(OUTD, '_tu_%s.cpp' % PKG)
parts = [ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
         '#ifndef FPGATE_LAND\n#define FPGATE_LAND 8\n#endif',
         shim, 'using namespace AscendC;\n', '#define RADIUS_HAVE_VEC 1\n', DUMP,
         '#include "%s"\n' % kpath.replace(chr(92), '/'),
         '#include "%s"\n' % drv.replace(chr(92), '/')]
io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
exe = os.path.join(OUTD, '_lanes_%s.exe' % PKG)
p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu,
                    '-I', os.path.join(DRV_DIR, 'inc'), '-I', os.path.join(ROOT, 'tools'),
                    '-I', os.path.join(ROOT, 'build', 'research', '2dtile'),
                    '-I', os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel')],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
if p.returncode != 0:
    print((p.stdout or '') + (p.stderr or ''))
    sys.exit(1)

print('== %s · c6 阶梯执行器用量（bn=40）==' % PKG)
print('   %-20s %8s %8s %7s %7s %7s %7s %8s  %s'
      % ('case', 'L/Q', 'S/Q', 'T0', 'T1', 'T2', 'slow', 'Q', 'note'))
for (name, n, m, d, k, r, dt, ign, same, half, small, mode, off8) in CASES:
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 17
    _, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
    cpath = os.path.join(OUTD, '_c_%s.txt' % name)
    opath = os.path.join(OUTD, '_o_%s.txt' % name)
    REF.dump_case(c, cpath)
    p = subprocess.run([exe, cpath, opath, '40', str(small), mode, str(off8)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    line = [ln for ln in (p.stderr or '').split('\n') if ln.startswith('[C]')]
    if p.returncode != 0 or not line:
        print('   %-20s RC=%s %s' % (name, p.returncode, (p.stderr or '')[:120]))
        continue
    kv = dict(t.split('=') for t in line[-1][4:].split())
    L, S, Q = int(kv['L']), int(kv['S']), int(kv['Q'])
    got = REF.load_out(opath)
    exp = REF.golden(c, {'excl': 'attr'})
    diff = int((got != exp).sum())
    print('   %-20s %8.1f %8.2f %7s %7s %7s %7s %8d  %s'
          % (name, L / max(Q, 1), S / max(Q, 1), kv['T0'], kv['T1'], kv['T2'], kv['SL'], Q,
             'diff=%d' % diff))
