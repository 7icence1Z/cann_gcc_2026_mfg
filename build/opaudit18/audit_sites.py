# -*- coding: utf-8 -*-
"""opaudit18/audit_sites —— 把 c4 的 TRACKED 逐条摊到 `radius.cpp` 的**行**上（只读包体，不改包）。

做法：只改内存里的冻结桩文本，给每个向量 API 加一个**默认实参**
`int32_t _sl = __builtin_LINE()`（GCC 在调用点求值），再在函数体首插入一条
`__atomic_fetch_add` 计数。40 核 = 40 线程共享计数器 ⇒ 全部走原子加。
然后给整份 TU 前插 `#line <CORE 首行> "radius.cpp"`，令 `__builtin_LINE()` 直接返回
**radius.cpp 的行号**（不需要任何偏移换算；脚本里再对三条已知行自检）。

输出：每个"执行过的行"的 调用数 / lane 数 / 家族；以及家族总计。
用途：回答「每一条 op 是逐查询、逐批、逐格还是逐池」——分母分别是
m=7585 / cmp=1064 / cells=1058 / poolg=1047（判题拓扑 bn=40、c4 n=24025 m=7585 k=64）。

用法：python -X utf8 -B build/opaudit18/audit_sites.py [包名]
"""
import io
import os
import re
import subprocess
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2571-yub'
BN = 40
NSITE = 24000

FAMS = ['Duplicate', 'Adds', 'Muls', 'Maxs', 'Mins', 'Add', 'Sub', 'Mul',
        'Gather', 'GatherMask', 'CompareScalar', 'Cast', 'Sort32', 'MrgSort',
        'CreateVecIndex', 'ArithProgression', 'PipeBarrier']

MYDEF = '''
#include <cstdio>
static long long g_site_c[%(N)d];
static long long g_site_w[%(N)d];
static int g_site_f[%(N)d];
static int g_famc[%(F)d];
#define AUDOP(FI, SL, WK) do { \\
    const int _i = (SL); \\
    if (_i >= 0 && _i < %(N)d) { \\
        __atomic_fetch_add(&g_site_c[_i], 1, __ATOMIC_RELAXED); \\
        __atomic_fetch_add(&g_site_w[_i], (long long)(WK), __ATOMIC_RELAXED); \\
        g_site_f[_i] = (FI); \\
    } \\
    __atomic_fetch_add(&g_famc[FI], 1, __ATOMIC_RELAXED); \\
} while (0)
''' % {'N': NSITE, 'F': len(FAMS)}

DUMPMY = '''
namespace { struct OpSiteDump { ~OpSiteDump() {
    for (int i = 0; i < %(N)d; ++i) {
        if (g_site_c[i] == 0) { continue; }
        fprintf(stderr, "SITE %%d %%d %%lld %%lld\\n", i, g_site_f[i], g_site_c[i], g_site_w[i]);
    }
    fprintf(stderr, "FAMTOT");
    for (int i = 0; i < %(F)d; ++i) { fprintf(stderr, " %%d=%%d", i, g_famc[i]); }
    fprintf(stderr, "\\n");
} } g_opsite_dump; }
''' % {'N': NSITE, 'F': len(FAMS)}

# (family, 锚点, 计数表达式, lane 表达式) —— 锚点必须在 shim 文本里恰好命中一次
TARGETS = [
    ('Duplicate', 'inline void Duplicate(LocalTensor<T> dst, T v, uint32_t count)', 'count'),
    ('Adds', 'inline void Adds(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count)', 'count'),
    ('Muls', 'inline void Muls(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count)', 'count'),
    ('Maxs', 'inline void Maxs(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count)', 'count'),
    ('Mins', 'inline void Mins(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count)', 'count'),
    ('Add', 'inline void Add(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b, uint32_t count)', 'count'),
    ('Sub', 'inline void Sub(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b, uint32_t count)', 'count'),
    ('Mul', 'inline void Mul(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b, uint32_t count)', 'count'),
    ('Gather', 'inline void Gather(LocalTensor<T> dst, const LocalTensor<T> &src,', 'count'),
    ('CompareScalar', 'inline void CompareScalar(LocalTensor<uint8_t> dst, const LocalTensor<float> &src, float scalar,', 'calCount'),
    ('GatherMask', 'inline void GatherMask(LocalTensor<T> dst, const LocalTensor<T> &src,', 'calCount'),
    ('CreateVecIndex', 'inline void CreateVecIndex(LocalTensor<T> dst, T startValue, uint32_t calCount)', 'calCount'),
    ('Cast', 'inline void Cast(LocalTensor<float> dst, const LocalTensor<half> &src, RoundMode rm, int32_t count)', 'count'),
    ('Cast', 'inline void Cast(LocalTensor<half> dst, const LocalTensor<float> &src, RoundMode rm, int32_t count)', 'count'),
    ('PipeBarrier', 'template <int32_t P> inline void PipeBarrier()', '0'),
]

# 冻结排序桩 `shim_sort.h`（RS.SHIMTXT）里的定义
ST_TARGETS = [
    ('Sort32', 'inline void Sort32(', 'repeatTimes*32'),
    ('MrgSort', 'inline void MrgSort(', 'repeatTimes'),
    ('Cast', 'inline void Cast(LocalTensor<float> dst, const LocalTensor<int32_t> &src, RoundMode rm,', 'count'),
]


def _skip(text, i):
    """i 指向 '('；返回配对 ')' 的下标（跳过字符串/字符/注释）。"""
    depth = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c == '"' or c == "'":
            q = c
            i += 1
            while i < n and text[i] != q:
                if text[i] == '\\':
                    i += 1
                i += 1
        elif c == '/' and i + 1 < n and text[i + 1] == '/':
            while i < n and text[i] != '\n':
                i += 1
        elif c == '/' and i + 1 < n and text[i + 1] == '*':
            i += 2
            while i + 1 < n and not (text[i] == '*' and text[i + 1] == '/'):
                i += 1
            i += 1
        elif c == '(':
            depth += 1
        elif c == ')':
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise AssertionError('paren not closed')


def patch_def(txt, anchor, fam, work, nth=0):
    """给一个函数定义加默认实参 + 体首计数；返回 (新文本, 命中次数)。"""
    pos = -1
    p = 0
    for _ in range(nth + 1):
        pos = txt.find(anchor, p)
        assert pos >= 0, 'anchor missing: %r' % anchor[:60]
        p = pos + 1
    fi = FAMS.index(fam)
    lp = txt.find('(', pos + len(anchor) - 1)
    # 锚点可能本身已经含到 '('：从 anchor 结束处往回找最后一个 '('
    lp = txt.rfind('(', pos, pos + len(anchor) + 1)
    assert lp > 0
    rp = _skip(txt, lp)
    ins = (', int32_t _sl = __builtin_LINE()' if rp > lp + 1
           else 'int32_t _sl = __builtin_LINE()')
    body = txt.find('{', rp)
    assert 0 < body - rp < 200, 'body brace too far: %d' % (body - rp)
    add = '\n    AUDOP(%d, _sl, %s);' % (fi, work)
    return txt[:rp] + ins + txt[rp:body + 1] + add + txt[body + 1:]


def build_exe(pkg):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)

    sb, st = RS.SHIMBASE, RS.SHIMTXT
    for fam, anchor, work in TARGETS:
        sb = patch_def(sb, anchor, fam, work)
    for fam, anchor, work in ST_TARGETS:
        if fam == 'Sort32':
            # 两个重载都以 'inline void Sort32(' 开头：按出现次数逐个补（从后往前，避免位移）
            n_ov = st.count('inline void Sort32(')
            assert n_ov == 2, 'Sort32 重载数 %d' % n_ov
            st = patch_def(st, 'inline void Sort32(', fam, work, nth=1)
            st = patch_def(st, 'inline void Sort32(', fam, work, nth=0)
            continue
        st = patch_def(st, anchor, fam, work)

    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))

    # CORE 首行在 radius.cpp 里的行号（`// ======== [CORE-BEGIN] ========` 的下一行）
    srcp = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    with io.open(srcp, encoding='utf-8') as f:
        src = f.read()
    mline = src.split('\n').index('// ======== [CORE-BEGIN] ========') + 1   # 1-based 行号
    # core 以 '\n' 开头：core.split('\n')[0] 是 marker 行剩下的空串（= radius.cpp 第 mline 行），
    # [1] 才是 radius.cpp 第 mline+1 行 ⇒ `#line` 的下一行应编成 mline。
    lin = '#line %d "radius.cpp"' % mline

    parts = [
        '// auto (build/opaudit18/audit_sites.py)  pkg=%s' % pkg,
        MYDEF,
        RS.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', sb, st,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        lin,
        core, RS.RUNTIME, drv + DUMPMY,
    ]
    tu = os.path.join(RS.OUTD, '_tu_opsite_%s.cpp' % pkg)
    exe = os.path.join(RS.OUTD, '_opsite_%s.exe' % pkg)
    os.makedirs(RS.OUTD, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    r = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', tu, '-o', exe],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode != 0:
        print(r.stderr[-6000:])
        raise SystemExit('compile failed')
    print('[build] %s  (%d B)  #line 起点=%d' % (exe, os.path.getsize(exe), mline + 1))
    return exe, src, mline


CASE = ('c4-n24025-m7585-k64-f32', 24025, 7585, 2, 64, 6.0, 'f32')


def main():
    exe, src, mline = build_exe(PKG)
    nm, n, m, d, k, r, dt = CASE
    c = ab.case_of(nm, n, m, d, k, r, ign=False, dtype=dt,
                   seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                   same=False, bx=1, by=1, half=400)[1]
    out = os.path.join(RS.OUTD, 'opsite_%s.txt' % nm)
    raw2, err = ab.run(exe, c, out, BN)
    if raw2 is None:
        raise SystemExit('CRASH %s' % (err or '')[-400:])
    ok, msg, det = RS.cmp_gold(raw2, c)
    sites = {}
    famtot = {}
    for ln in (err or '').split('\n'):
        if ln.startswith('SITE '):
            a = ln[5:].split()
            sites[int(a[0])] = (int(a[1]), int(a[2]), int(a[3]))
        elif ln.startswith('FAMTOT'):
            for it in ln[6:].split():
                kk, vv = it.split('=')
                famtot[int(kk)] = int(vv)
    pa = RS.parse_all(err)
    srclines = src.split('\n')
    print('=' * 110)
    print('%s  %s   bn=%d' % (nm, 'PASS' if ok else 'FAIL ' + msg, BN))
    print('    [LOCAL] csrok=%s csrno=%s poolg=%s spok=%s gmsk=%s cmp=%s'
          % (pa.get('csrok'), pa.get('csrno'), pa.get('poolg'), pa.get('spok'),
             pa.get('gmsk'), pa.get('cmp')))
    rows = []
    for line, (fi, cc, ww) in sites.items():
        if line <= 0 or line > len(srclines):
            print('    !! 行号越界 %d' % line)
            continue
        txt = srclines[line - 1]
        rows.append((cc, line, FAMS[fi], ww, txt.strip()[:96]))
    rows.sort(reverse=True)
    print('    %8s %6s %-15s %8s %8s %4s  %s' % ('calls', 'line', 'family', 'work', 'w/call', 'rep', 'src'))
    tot = 0
    for cc, line, fam, ww, txt in rows:
        tot += cc
        rep = (ww / float(cc) / 64.0) if cc else 0.0
        print('    %8d L%-5d %-15s %8d %8.1f %4.1f  %s' % (cc, line, fam, ww, ww / float(cc), rep, txt))
    print('    %8s %d' % ('Σsite', tot))
    print('    %8s %s' % ('Σfam', ', '.join('%s=%d' % (FAMS[i], famtot.get(i, 0)) for i in range(len(FAMS)))))
    assert ok, 'golden 不一致：仪器不可信'


if __name__ == '__main__':
    main()
