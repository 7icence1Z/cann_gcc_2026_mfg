# -*- coding: utf-8 -*-
"""v2129-t34-c8unlock-csr2 定向验证（T32 基线 + v2125 全部 + v2126 的两行）。

本包 = `v2125-us4-c8unlock-div32` 整目录 + `v2126-csr-l1l2l5` 的**两行代码**：
  1. 删 `RadiusGlobalCSR` 内 bbox `PipeBarrier<PIPE_ALL>` 之后、`if (bad)` 之前的 `syncAll(); // #1b`
  2. `RadiusGlobalCSR` 内 `const int32_t as = (int32_t)((al + 255u) & ~255u);`
     → `const int32_t as = (int32_t)((al + 63u) & ~63u);`
     （`RadiusSmallDirect` 的 `const uint32_t as = (al + 255u) & ~255u;` **不动**）

本脚本**不修改**任何既有脚本：它 import `build/v2125_verify.py` 与 `build/v2126_verify.py`，
只覆盖两模块的包路径常量（PKG/KERNEL/HOST/TILH/OUTD），再调用它们各自的测试函数。

证据四段：
  0) 本包静态门：与 v2125 的 diff 恰 2 行；host/两个 tiling 头与 v2125 逐字节相同；
     `syncAll()` 8→7；`as` 63 对齐恰 1 处、255 对齐恰 1 处且属于 `RadiusSmallDirect`；
     4 文件 LF-only、合计 < 390000 B。
  1) v2125 静态门 + 入口级 74 格（bn=1/14/20/40，diff=0）
  2) v2126 的 40 线程真同步 CSR 门（A==B / ok=40/40 / unwritten=0 / viol=0 / Σnq==m）
  3) v2126 的 29 用例矩阵 × bn∈{1,40}（58/58 逐字节）

用法：
  python -X utf8 -B build/v2129_verify.py               # 全跑
  python -X utf8 -B build/v2129_verify.py --only0       # 只跑本包静态门（秒级）
  python -X utf8 -B build/v2129_verify.py --only1       # v2125 静态 + 入口级
  python -X utf8 -B build/v2129_verify.py --onlycsr     # v2126 CSR 门
  python -X utf8 -B build/v2129_verify.py --only3       # 29 用例矩阵
"""
import difflib
import hashlib
import importlib.util
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = 'v2129-t34-c8unlock-csr2'
BASE = 'v2125-us4-c8unlock-div32'
SRC = 'v2126-csr-l1l2l5'
PKGDIR = os.path.join(ROOT, 'ops', 'radius', PKG)
BASEDIR = os.path.join(ROOT, 'ops', 'radius', BASE)
SRCDIR = os.path.join(ROOT, 'ops', 'radius', SRC)
FILES4 = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
          'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
OUTD = os.path.join(ROOT, 'build', 'v2129_verify_out')
os.makedirs(OUTD, exist_ok=True)

FAILS = []


def fail(msg):
    FAILS.append(msg)
    print('  *** FAIL: ' + msg)


def rb(p):
    with open(p, 'rb') as f:
        return f.read()


def rt(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read()


def md5(b):
    return hashlib.md5(b).hexdigest()


# ================================================================ 0) 本包静态门
def part0():
    print('\n=== 0) v2129 静态门：血统 + 恰 2 行 + LF-only + 体积 ===')
    n_ck = 0

    def ck(desc, cond, extra=''):
        nonlocal n_ck
        n_ck += 1
        print('  [%2d] %-62s %s %s' % (n_ck, desc, 'OK' if cond else 'FAIL', extra))
        if not cond:
            fail('0 ' + desc)

    # ---- 0a：4 文件与 v2125 的关系 ----
    md5s = {}
    total = 0
    for rel in FILES4:
        b = rb(os.path.join(PKGDIR, rel))
        bb = rb(os.path.join(BASEDIR, rel))
        md5s[rel] = md5(b)
        total += len(b)
        ck('LF-only：%s（CRLF=%d）' % (rel, b.count(b'\r\n')), b.count(b'\r\n') == 0)
        if rel == 'op_kernel/radius.cpp':
            ck('op_kernel/radius.cpp 相对 v2125 有改动（不是整包原样拷贝）', b != bb)
        else:
            ck('%s 与 v2125 逐字节相同' % rel, b == bb)
    ck('4 文件合计 %d B < 390000' % total, total < 390000)
    print('  4 文件 md5：')
    for rel in FILES4:
        print('    %-32s %s  %d B' % (rel, md5s[rel].upper(), len(rb(os.path.join(PKGDIR, rel)))))

    # ---- 0b：与 v2125 的 diff 恰 2 行（1 删 1 改） ----
    a = rt(os.path.join(BASEDIR, 'op_kernel/radius.cpp')).split('\n')
    b = rt(os.path.join(PKGDIR, 'op_kernel/radius.cpp')).split('\n')
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    ops = [o for o in sm.get_opcodes() if o[0] != 'equal']
    ck('kernel 相对 v2125 恰 2 个 diff hunk', len(ops) == 2, 'hunks=%d' % len(ops))
    dell = repl = 0
    seen = []
    for tag, i1, i2, j1, j2 in ops:
        old = a[i1:i2]
        new = b[j1:j2]
        seen.append((tag, old, new))
        if tag == 'delete':
            dell += i2 - i1
        elif tag == 'replace':
            repl += max(i2 - i1, j2 - j1)
    ck('恰 1 行删除 + 1 行替换', dell == 1 and repl == 1, 'del=%d repl=%d' % (dell, repl))
    for tag, old, new in seen:
        for s in old:
            print('    - %s' % s)
        for s in new:
            print('    + %s' % s)

    # ---- 0c：两行语义逐字 ----
    kt = rt(os.path.join(PKGDIR, 'op_kernel/radius.cpp'))
    ktc = kt
    ck('`syncAll(); // #1b` 已删（全文件 0 处）', '// #1b' not in ktc)
    ck('`RadiusGlobalCSR` 的 `as` = ceil64（63u）恰 1 处',
       ktc.count('const int32_t as = (int32_t)((al + 63u) & ~63u);') == 1)
    ck('`RadiusGlobalCSR` 的 255 对齐 `as` 已消失',
       ktc.count('const int32_t as = (int32_t)((al + 255u) & ~255u);') == 0)
    ck('`RadiusSmallDirect` 的 `as` 仍是 255 对齐（不动）',
       ktc.count('const uint32_t as  = (al + 255u) & ~255u;') == 1)
    # 函数归属：63 对齐那行必须落在 RadiusGlobalCSR 的 [body_start, body_end) 内
    i_fn = kt.index('bool RadiusGlobalCSR(const RadiusCoreArgs &a, SyncFn syncAll)')
    i_next = kt.index('template bool RadiusGlobalCSR<2, false, RadiusCsrNoSync>')
    i_as = kt.index('const int32_t as = (int32_t)((al + 63u) & ~63u);')
    ck('63 对齐的 `as` 在 RadiusGlobalCSR 函数体内', i_fn < i_as < i_next,
       'fn@%d as@%d next@%d' % (i_fn, i_as, i_next))
    ck('`syncAll()` 计数 = 7（v2125 = 8，v2126 = 7）',
       kt.count('syncAll();') == 7, 'count=%d' % kt.count('syncAll();'))
    ck('v2125 的 8 处 syncAll 为血统对照',
       rt(os.path.join(BASEDIR, 'op_kernel/radius.cpp')).count('syncAll();') == 8)

    # ---- 0d：host / tiling 与 v2125 逐字节相同（本包只动 kernel 两行） ----
    for rel in ('op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        ck('%s 与 v2125 md5 相同' % rel,
           md5(rb(os.path.join(PKGDIR, rel))) == md5(rb(os.path.join(BASEDIR, rel))))
    ck('host 显式写 tiling->spin = 0u（继承 v2125）',
       'tiling->spin = 0u;' in rt(os.path.join(PKGDIR, 'op_host/radius.cpp')))

    # ---- 0e：v2126 源包两行形态（血统核对） ----
    st = rt(os.path.join(SRCDIR, 'op_kernel/radius.cpp'))
    ck('v2126 源包同样无 `syncAll(); // #1b` 代码行',
       not any(('syncAll();' in ln and '// #1b' in ln) for ln in st.split('\n')))
    ck('本包同样无 `syncAll(); // #1b` 代码行',
       not any(('syncAll();' in ln and '// #1b' in ln) for ln in kt.split('\n')))
    ck('v2126 源包同样有 63 对齐的 `as`',
       st.count('const int32_t as = (int32_t)((al + 63u) & ~63u);') == 1)
    print('  0 静态门 %d 条完成' % n_ck)


# ================================================================ 复用两个既有 harness
def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def retarget(mod):
    mod.PKG = PKG
    mod.KERNEL = os.path.join(PKGDIR, 'op_kernel/radius.cpp')
    mod.HOST = os.path.join(PKGDIR, 'op_host/radius.cpp')
    mod.OUTD = OUTD
    if hasattr(mod, 'TILH'):
        mod.TILH = os.path.join(PKGDIR, 'op_kernel/radius_tiling.h')
    os.makedirs(mod.OUTD, exist_ok=True)
    return mod


def main():
    only = set(a for a in sys.argv[1:] if a.startswith('--'))
    run_all = not only
    m25 = retarget(load('v2125_verify', os.path.join(ROOT, 'build', 'v2125_verify.py')))
    m26 = retarget(load('v2126_verify', os.path.join(ROOT, 'build', 'v2126_verify.py')))

    if run_all or '--only0' in only or '--only1' in only:
        part0()
    if run_all or '--only1' in only:
        m25.part0_static()
        m25.part2_entry()
    if run_all or '--onlycsr' in only:
        print('\n=== 2) v2126 的 40 线程真同步 CSR 门（复用 build/v2126_verify.py）===')
        exeA = m26.compile_tu('v2129_csr_A', False, m26.DRV_CSR)
        exeB = m26.compile_tu('v2129_csr_B', True, m26.DRV_CSR)
        m26.part2_csr(exeA, exeB)
    if run_all or '--only3' in only:
        m26.part3_matrix()

    all_fails = FAILS + m25.FAILS + m26.FAILS
    print('\n=== SUMMARY ===')
    print('  本包静态门 FAIL=%d / v2125 harness FAIL=%d / v2126 harness FAIL=%d'
          % (len(FAILS), len(m25.FAILS), len(m26.FAILS)))
    if all_fails:
        print('RESULT: FAIL (%d)' % len(all_fails))
        for f in all_fails[:30]:
            print('   - ' + f)
        sys.exit(1)
    print('RESULT: PASS（静态 2 行 + v2125 入口 74 格 + 40 线程 CSR + 29×2 矩阵 全绿）')


if __name__ == '__main__':
    main()
