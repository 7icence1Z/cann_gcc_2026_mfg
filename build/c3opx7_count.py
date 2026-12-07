# -*- coding: utf-8 -*-
"""v2376-c3opx7 执行计数驱动（新建脚本，**不是**常设门禁；不改任何包本体）。

AGENTS 速查 ⑳ 要求：任何依赖"每核工作量 / 分区 / 核数"的新分支，五道门对它零覆盖，
必须另报**插桩执行计数**。本脚本就是那个计数，回答三个问题：

  Q1 `RadiusGridScan` 的 `!segGate` 支在本地各 fixture / 各 bn 下**到底进没进**（`x_branch`）；
  Q2 探针 `if (opx7)` **执行了几次**（`x_probe`），是否等于「查询数 × 点块数」；
  Q3 打印 shim 的 `g_n_vec`：它对每个 `Adds` 加一 ⇒ `Δvec == 7 × x_probe` 是最硬的"真执行"证据。

用法：python -X utf8 -B build/c3opx7_count.py [包名 ...]
"""
import io
import os
import subprocess
import sys
import time
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab

PKGS = sys.argv[1:] or ['v2335-us4-fma', 'v2376-c3opx7']

DECL2 = RS.DECL + (
    'static long long g_x_branch = 0;   // if (!segGate) 支进入次数\n'
    'static long long g_x_probe  = 0;   // if (opx7) 探针进入次数（老包没有这个锚点）\n'
    'static long long g_x_seg    = 0;   // if (segGate) 那一支（else 分支）进入次数\n'
)
DUMP2 = RS.DUMP + (
    '\nnamespace { struct V2376Dump { ~V2376Dump() {\n'
    '    fprintf(stderr, "XR branch=%lld probe=%lld seg=%lld vec=%lld get=%lld dc=%lld bar=%lld\\n",\n'
    '        g_x_branch, g_x_probe, g_x_seg,\n'
    '        AscendC::g_n_vec, AscendC::g_n_get, AscendC::g_n_dc, AscendC::g_n_bar);\n'
    '} } g_v2376_dump; }\n'
)

ANK_BRANCH = 'if (!segGate) {'
ANK_PROBE = 'if (opx7) {'

# c3 的三个配置：判题拓扑猜测 / v2324 的 c3 fixture / 五道门的 bn=1
CASES = [
    ('c3-guess-n18432-m360-bn40', 18432, 360, 2, 64, 6.0, 'f16', 40),
    ('c3-v2324-n16384-m8192-bn40', 16384, 8192, 2, 64, 6.0, 'f16', 40),
    ('c3-guess-n18432-m360-bn1', 18432, 360, 2, 64, 6.0, 'f16', 1),
    # run_suite 里那条 `c3-d2k64-f16` 的原样参数：它是五道门里**唯一**会进探针判据的用例
    ('c3-suite-n4097-m33-bn1', 4097, 33, 2, 64, 6.0, 'f16', 1),
]


def build_exe(pkg):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))

    n_branch = core.count(ANK_BRANCH)
    assert n_branch == 1, '!segGate 锚点命中 %d 次' % n_branch
    core = core.replace(ANK_BRANCH,
                        '__atomic_fetch_add(&g_x_branch, 1, __ATOMIC_RELAXED); ' + ANK_BRANCH)
    n_probe = core.count(ANK_PROBE)
    if n_probe == 1:
        core = core.replace(ANK_PROBE,
                            '__atomic_fetch_add(&g_x_probe, 1, __ATOMIC_RELAXED); ' + ANK_PROBE)
    parts = [
        '// auto (build/c3opx7_count.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL2, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', RS.SHIMBASE, RS.SHIMTXT,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + DUMP2,
    ]
    tag = '_x7_' + pkg
    tu = os.path.join(RS.OUTD, '_tu%s.cpp' % tag)
    exe = os.path.join(RS.OUTD, '_%s.exe' % tag)
    os.makedirs(RS.OUTD, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败（%s）' % pkg)
    return exe, n_probe


def run_case(exe, name, n, m, d, k, r, dt, bn):
    c = ab.case_of(name, n, m, d, k, r, ign=False, dtype=dt,
                   seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                   same=False, bx=1, by=1, half=400)[1]
    out = os.path.join(RS.OUTD, 'x7_%s.txt' % name)
    raw, err = ab.run(exe, c, out, bn)
    if raw is None:
        return None, {'diff': 'CRASH'}, (err or '')[-200:]
    ok, msg, det = RS.cmp_gold(raw, c)
    st = RS.parse_all(err)
    for ln in (err or '').split('\n'):
        if ln.startswith('XR '):
            for it in ln[3:].split():
                kv = it.split('=', 1)
                if len(kv) == 2:
                    try:
                        val = int(kv[1])
                    except ValueError:
                        continue
                    st['x_' + kv[0] if kv[0] in ('branch', 'probe', 'seg') else kv[0]] = val
    st['diff'] = 'PASS' if ok else 'FAIL(%s)' % msg
    return ok, st, det


def main():
    ref_pkg = PKGS[0]
    vecs = {}
    print('=' * 124)
    print('[c3opx7_count] 插桩执行计数   （x_branch = `if (!segGate)` 进入次数；x_probe = 探针进入次数）')
    print('=' * 124)
    hdr = ('%-8s %-28s %-4s %-7s %-8s %-8s %-8s %-10s %-6s' %
           ('pkg', 'case', 'bn', 'diff', 'x_branch', 'x_probe', 'Δvec', 'exp=7*probe', 'get'))
    print(hdr)
    for pkg in PKGS:
        short = pkg.split('-')[0]
        exe, n_probe_anchor = build_exe(pkg)
        for (name, n, m, d, k, r, dt, bn) in CASES:
            ok, st, det = run_case(exe, name, n, m, d, k, r, dt, bn)
            v = st.get('vec')
            ref = vecs.get(name)          # 血统先跑，故老包自己的行 ref 为 None
            dvec = ('%+d' % (v - ref)) if (ref is not None and v is not None) else '-'
            if pkg == ref_pkg and v is not None:
                vecs[name] = v
            probe = st.get('x_probe', 0)
            print('%-8s %-28s b%-3d %-7s %-8s %-8s %-8s %-10s %-6s' % (
                short, name, bn, st.get('diff', '?'),
                st.get('x_branch', 0), probe if n_probe_anchor == 1 else '(no anchor)',
                dvec, '%d' % (7 * probe), st.get('get', 0)))
            if ok is False:
                print('     └ %s %s' % (st.get('diff'), det))
        # 记血统的 vec 基线
    print('-' * 124)
    print('读法：')
    print('  ① `x_branch=0` ⇒ 该配置走的是 `segGate` 那一支，`!segGate` 里的任何改动零执行；')
    print('  ② `x_probe` 应等于「查询总数 × 点块数」，`Δvec` 应精确等于 `7 × x_probe`；')
    print('  ③ `c3-v2324-...` 与 `c3-...-bn1` 两行的 `x_branch=0` 就是"五道门对本探针零覆盖"的实证。')


if __name__ == '__main__':
    main()
