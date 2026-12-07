
# -*- coding: utf-8 -*-
"""v2114-c6-csr-true 的 40 线程真同步验证（派生自 build/v2108_verify/_run_v2108_child.py）。

做法：读冻结的 v2108 child，替换 PKG / OUTD / CASES 三处，并按本包的实际设计放松三条断言：
  ① want_part 未知（填 -1 表示不判）② 命中例只要求 aln_rem == 0（kScal 例本来就不走批量写，aln_n == 0）
  ③ 进 CSR / 一致回退的**总数**由 CASES 现算，不再写死 48 / 10。
期望值（hit / Gs / Cp）不是抄的，是本文件里的 expect() **逐行复刻 kernel 的容量枚举**算出来的。
"""
import io, os, re, subprocess, sys
sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'
CHILD = os.path.join(ROOT, 'build', 'v2108_verify', '_run_v2108_child.py')
OUTD = os.path.join(ROOT, 'build', 'v2114_verify', '_out')
PKG = 'v2114-c6-csr-true'
KS = [4, 6, 8, 10, 12, 16, 20, 24, 30, 32, 48, 50]
NS = [512, 2048, 4096, 6000]
MS = [1024, 4096, 16384]


def expect(n, m, k):
    pSE = (4 * n + 31) & ~31
    qStep = (4 * m + 31) & ~31
    npA, nqA = 3, 4
    gO = m * k * 8
    rst = (k + 7) & ~7
    stB = (4 * rst * m + 31) & ~31
    if (k & 3) == 0:
        stB = 0
    for Gc in [32, 24, 16, 12, 8]:
        cp = (Gc * Gc + 7) & ~7
        hB = 40 * 8 * 4 + 2 * 40 * cp * 4
        plA = npA * pSE
        for hi in range(2):
            hO1 = (hi == 1)
            sN = 2 if (k & 3) else 1
            for si in range(sN):
                stg = (si == 0)
                stBc = stB if stg else 0
                a0 = nqA * qStep + plA + (0 if hO1 else hB) + stBc
                a1 = hB if hO1 else 0
                if a0 + 32 <= gO and a1 + 32 <= gO:
                    return (1, Gc, cp, 'o1' if hO1 else 'o0', 'stg' if stg else 'scal')
    return (0, 0, 0, '-', '-')


def build_cases(full):
    rows = []
    for ki, k in enumerate(KS):
        for ni, n in enumerate(NS):
            cand = [m for m in MS if m * k >= 65536 and m >= 1024] or [16384]
            m = cand[0]
            if full and k >= 16:
                for m2 in cand:
                    rows.append((k, n, m2))
            else:
                rows.append((k, n, m))
    seen = set()
    out = []
    for (k, n, m) in rows:
        if (k, n, m) in seen:
            continue
        seen.add((k, n, m))
        hit, Gs, Cp, lay, mod = expect(n, m, k)
        nm = 'k%d-n%d-m%d' % (k, n, m)
        out.append((nm, n, m, 2, k, 0.1260, 0, 0, 0, 0, hit, Gs, Cp, -1, lay, mod))
    return out



LEGACY = [  # 非 kAny 档（fp16 / D=3 / 父包旧形状）的回归集：期望值取父包设计（v2108 已冻结的那套）
    ('rg-c3-k24-m1024', 16384, 1024, 2, 24, 0.1260, 1, 1, 24, 576),
    ('rg-c4-k64',       20480, 22272, 2, 64, 0.1260, 0, 1, 32, 1024),
    ('rg-c4-k32-m8k',   16384, 8192, 2, 32, 0.1260, 0, 1, 32, 1024),
    ('rg-c5-d3-k64',    61440, 5120, 3, 64, 0.1000, 0, 1, 10, 1000),
    ('rg-c5-d3-f16',    61440, 5120, 3, 64, 0.1000, 1, 1, 10, 1000),
    ('rg-f16-k24-n8k',  8192, 32768, 2, 24, 0.1260, 1, 1, 32, 1024),
    ('fb-f16-k8',       8192, 32768, 2, 8, 0.1260, 1, 0, 0, 0),
    ('fb-d3-k8',        8192, 32768, 3, 8, 0.1260, 0, 0, 0, 0),
    ('fb-k5-f16',       4096, 32768, 2, 5, 0.1260, 1, 0, 0, 0),
    ('fb-k5-d3',        4096, 32768, 3, 5, 0.1260, 0, 0, 0, 0),
]


def legacy_cases():
    out = []
    for (nm, n, m, d, k, r, f16, hit, Gs, Cp) in LEGACY:
        out.append((nm, n, m, d, k, r, f16, 0, 0, 0, hit, Gs, Cp, -1, 'legacy', '-'))
    return out


def main():
    full = '--full' in sys.argv
    legacy = '--legacy' in sys.argv
    only = [a for a in sys.argv[1:] if not a.startswith('-')]
    cases = legacy_cases() if legacy else build_cases(full)
    if only:
        cases = [c for c in cases if any(t in c[0] for t in only)]
    print('== v2114 40 线程真同步验证：%d 个用例 ==' % len(cases))
    print('  %-16s %-6s %-6s %-3s %-4s %-5s %-4s %s' % ('name', 'n', 'm', 'k', 'hit', 'Gs', 'Cp', '布局'))
    for c in cases:
        print('  %-16s %-6d %-6d %-3d %-4d %-5d %-4d hO1=%s/%s' % (c[0], c[1], c[2], c[4], c[10], c[11], c[12], c[14], c[15]))
    src = io.open(CHILD, encoding='utf-8').read()
    src = src.replace("PKG = 'v2108-c6-csr-unlock'", "PKG = '%s'" % PKG, 1)
    src = src.replace(r"OUTD = r'D:\cann_gcc_2026_mfg\build\v2108_verify\_out'",
                      "OUTD = r'%s'" % OUTD, 1)
    i0 = src.index('CASES = [')
    i1 = src.index('\n]\n', i0) + 3
    lit = ['CASES = [',
           '    # [v2114] 期望值由 build/v2114_verify.py 的 expect() 复刻 kernel 容量枚举算出（预登记）',
           '    #   name, n, m, d, k, r, f16, ign, same, hot, hit, want_Gs, want_Cp, want_part']
    for c in cases:
        lit.append("    ('%s', %d, %d, %d, %d, %.4f, %d, %d, %d, %d, %d, %d, %d, %d),"
                   % (c[0], c[1], c[2], c[3], c[4], c[5], c[6], c[7], c[8], c[9], c[10], c[11], c[12], c[13]))
    lit.append(']')
    lit.append('')
    src = src[:i0] + '\n'.join(lit) + src[i1:]
    nrep = 0
    def sub(old, new):
        nonlocal nrep
        if src.count(old) != 1:
            raise SystemExit('patch hit %d :: %r' % (src.count(old), old[:70]))
        nrep += 1
        return src.replace(old, new)
    src = sub('    _nh = _nmiss = _bad2 = 0',
              '    NH = sum(1 for _c in CASES if _c[10])\n    NM = len(CASES) - NH\n    _nh = _nmiss = _bad2 = 0')
    src = sub('_cond.append(_pt == _wpt)', '_cond.append((_wpt < 0) or (_pt == _wpt))')
    src = sub('_cond.append((_al[0] > 0) and (_al[1] == 0))', '_cond.append(_al[1] == 0)')
    src = sub('if _nh != 48:', 'if _nh != NH:')
    src = sub("print('  FAIL：真进 CSR 的用例数 %d != 预登记 %d' % (_nh, 48))",
              "print('  FAIL：真进 CSR 的用例数 %d != 预登记 %d' % (_nh, NH))")
    src = sub('if _nmiss != 10:', 'if _nmiss != NM:')
    src = sub("print('  FAIL：一致回退的用例数 %d != 预登记 %d' % (_nmiss, 10))",
              "print('  FAIL：一致回退的用例数 %d != 预登记 %d' % (_nmiss, NM))")
    gsv = sorted(set(c[11] for c in cases if c[10]))
    _gt = ', '.join(str(x) for x in gsv) + (',' if len(gsv) == 1 else '')
    src = sub('for _need in (32, 24, 16, 12, 8):', 'for _need in (%s):' % _gt)
    os.makedirs(os.path.join(ROOT, 'build', 'v2114_verify'), exist_ok=True)
    os.makedirs(OUTD, exist_ok=True)
    out = os.path.join(ROOT, 'build', 'v2114_verify', '_run_v2114_child.py')
    io.open(out, 'w', encoding='utf-8', newline='\n').write(src)
    print('  生成 %s（%d 处 patch，Gs 档位要求 %s）' % (out, nrep, gsv))
    sys.stdout.flush()
    rc = subprocess.run([sys.executable, '-X', 'utf8', '-B', out] + (['--'] + only if only else [])).returncode
    print('  child exit=%d' % rc)
    raise SystemExit(rc)


main()
