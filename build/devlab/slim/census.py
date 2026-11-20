# -*- coding: utf-8 -*-
"""体积普查（slim-fast / 体积专线）

本机没有 bisheng / clang（c220 交叉编译器），所以**拿不到真机 AICore 机器码**。
这里用两级代理：

  A) `core=` 文本字节（与 build/_syn_new.py 完全同一口径）—— 项目既有代理指标，
     已被第 164 炮标定过：v373 core=61560 / .cpp 98056；v378 core=67670 / .cpp 105756
     （即 core 与 .cpp 同步增长，两者都是「装载体积」的单调代理）。
  B) **x86-64 g++ -O2 的 .o .text 字节 + 逐符号字节** —— 比 A 更接近「指令体积」：
     inline/template 展开、死分支消除、模板实例化重复，全都在这一层体现。

B 不是 c220 的机器码，**绝对数值不可搬运**，但它对「删掉一整条实例化」这件事的
**相对**判别力远高于源码字节（能区分注释 / 声明 / 真正生成代码）。

用法：
  python -B build/devlab/slim/census.py <包名> [<包名> ...]
  python -B build/devlab/slim/census.py --delta <包名>      # 逐项消融，量归属字节
"""
import io
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'
HERE2T = os.path.join(ROOT, 'build', 'research', '2dtile')
sys.path.insert(0, HERE2T)
import ab2dt as A  # noqa: E402

SHIM = A.SHIM
GXX = A.GXX
NM = r'C:\mingw64\bin\nm.exe'
SIZE = r'C:\mingw64\bin\size.exe'
OUT = os.path.join(ROOT, 'build', 'devlab', 'slim', '_b')
os.makedirs(OUT, exist_ok=True)

_shim = io.open(SHIM, encoding='utf-8').read()
HEAD = [A.SIM.PRELUDE, A.SIM.HELPER, A.SIM.HALF_REF,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        '// default: LSB-first', _shim, 'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1', '']


def kernel_path(pkg):
    if os.path.isabs(pkg) or pkg.endswith('.cpp'):
        return pkg
    return os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')


def build_tu(pkg, name, core_mut=None):
    src = kernel_path(pkg)
    core = A.SIM.extract_core(src)
    if core_mut is not None:
        core = core_mut(core)
    drv = io.open(os.path.join(ROOT, 'build', 'devlab', 'slim', 'drv_slim.cpp'), encoding='utf-8').read()
    parts = ['// slim census :: %s' % name] + HEAD + [core, drv, '']
    tu = os.path.join(OUT, name + '.cpp')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    return tu, len(core)


def compile_obj(tu, name, opt='-O2'):
    obj = os.path.join(OUT, name + '.o')
    p = subprocess.run([GXX, opt, '-c', '-std=c++17', '-w', '-ffp-contract=off',
                        '-fno-asynchronous-unwind-tables', '-o', obj, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    return obj, p


def text_size(obj):
    p = subprocess.run([SIZE, '-A', obj], capture_output=True, text=True, encoding='utf-8', errors='replace')
    tot = 0
    for line in p.stdout.split('\n'):
        t = line.split()
        if len(t) >= 2 and t[0].startswith('.text'):
            try:
                tot += int(t[1])
            except ValueError:
                pass
    return tot


def symbols(obj):
    p = subprocess.run([NM, '--print-size', '--size-sort', '-C', obj],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    rows = []
    for line in p.stdout.split('\n'):
        t = line.split(' ', 3)
        if len(t) < 4:
            continue
        try:
            sz = int(t[1], 16)
        except ValueError:
            continue
        if t[3].startswith('.'):
            continue
        rows.append((sz, t[2], t[3]))
    rows.sort(reverse=True)
    return rows


def fn_total(syms):
    return sum(sz for sz, typ, s in syms if typ in ('T', 't', 'W', 'w'))


def short(sym):
    sym = re.sub(r'\(.*?\)', '(..)', sym)
    sym = sym.replace('RadiusCoreArgs const&', 'A&').replace('std::', '')
    return sym[:110]


def report(pkg, opt='-O2', show=14):
    name = 'c_' + re.sub(r'[^A-Za-z0-9]+', '_', pkg)
    tu, core_len = build_tu(pkg, name)
    obj, p = compile_obj(tu, name, opt)
    if p.returncode != 0:
        print('!! compile fail %s\n%s' % (pkg, (p.stderr or '')[:1500]))
        return None
    ts = text_size(obj)
    syms = symbols(obj)
    print('=== %-18s core=%d B  .text=%d B  symbols=%d  (%s)' % (pkg, core_len, ts, len(syms), opt))
    for sz, typ, s in syms[:show]:
        print('    %6d  %s  %s' % (sz, typ, short(s)))
    return {'pkg': pkg, 'core': core_len, 'text': ts, 'syms': syms, 'obj': obj}


def ablation(pkg, opt='-O2'):
    """逐项消融：把某个函数体换成空 / 把某条调用摘掉，量 .text 差。"""
    base = report(pkg, opt)
    if not base:
        return
    T0 = base['text']
    tests = []

    def drop_body(sig_re, label):
        def mut(core):
            m = re.search(sig_re, core)
            if not m:
                raise SystemExit('no match: ' + sig_re)
            return core
        tests.append((label, sig_re))

    # 1. RadiusRunRangeBlocked 调用摘掉（全部 4 个实例）
    def m1(c):
        return c.replace('RadiusRunRangeBlocked<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);', '/*removed*/;')
    # 2. RadiusGridScan 调用摘掉（4 实例）
    def m2(c):
        c = c.replace('if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }', '/*x*/')
        c = c.replace('if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }', '/*x*/')
        return c
    # 3. RadiusVecGateScan / Half 调用摘掉（只影响存在性，不删定义）
    def m3(c):
        return c.replace('RadiusVecGateScan<DD>(a, qs0, qs1, a0, b0, a1, b1);', '/*x*/')
    def m4(c):
        return c.replace('RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);', '/*x*/')
    # 4. RadiusScanQuery 调用摘掉（改成空 return）
    def m5(c):
        return c.replace('RadiusScanQuery<DD, FP16>(i, xb, xe, yb,', 'RadiusScanQuery<DD, FP16>(i, xb, xe, yb,')
    # 5. 只保留 DD=2 实例（DD=3 的两条 RadiusRunSegs 摘掉）
    def m6(c):
        return c.replace('if (d3) { RadiusRunSegs<3, true>(args_, s0, s1); } else { RadiusRunSegs<2, true>(args_, s0, s1); }',
                         'RadiusRunSegs<2, true>(args_, s0, s1);').replace(
                         'if (d3) { RadiusRunSegs<3, false>(args_, s0, s1); } else { RadiusRunSegs<2, false>(args_, s0, s1); }',
                         'RadiusRunSegs<2, false>(args_, s0, s1);')
    for label, mut in [('no RadiusRunRangeBlocked', m1),
                       ('no RadiusGridScan', m2),
                       ('no RadiusVecGateScan', m3),
                       ('no RadiusVecGateScanHalf', m4),
                       ('DD only =2 (drop DD=3)', m6)]:
        nm = 'c_ab_' + re.sub(r'[^A-Za-z0-9]+', '_', label)
        try:
            tu, cl = build_tu(pkg, nm, mut)
        except SystemExit as e:
            print('  %-28s SKIP (%s)' % (label, e))
            continue
        obj, p = compile_obj(tu, nm, opt)
        if p.returncode != 0:
            print('  %-28s COMPILE FAIL %s' % (label, (p.stderr or '')[:300]))
            continue
        t = text_size(obj)
        print('  %-28s .text=%7d  Δ=%+7d  (%+5.1f%%)' % (label, t, t - T0, 100.0 * (t - T0) / T0))


if __name__ == '__main__':
    args = sys.argv[1:]
    if not args:
        args = ['v373-ntab']
    if args[0] == '--delta':
        for a in args[1:]:
            print('#### ablation %s' % a)
            ablation(a)
    else:
        for a in args:
            report(a)
