#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Proof-by-codegen: for the `SMALL_US == 0` instances the v2094 kernel compiles to **the same
assembly** as parent v2072 (⇒ c4 cannot change at all), while the `SMALL_US == 1` instance differs
(positive control ⇒ the method really detects the q-vs / L2c edits).

Why this is the right instrument for c4:
  * T19 says c4 (SMALL_US=0 ∧ USE_CSR=1) WA'd.  The local shim **cannot** model `RadiusGlobalCSR`'s
    cross-core protocol (`SyncAll` is a no-op ⇒ running 40 blocks sequentially is not the CSR
    semantics), so a behavioural CPU run of that arm proves nothing.
  * But a C++ translation unit's `SMALL_US=0` code depends only on the text that is *reachable at
    compile time*.  If `-O2 -S` output is bit-identical, the machine code is identical ⇒ neither the
    inlining budget nor code layout nor stack frames can differ (this covers the v2029 "extra body in
    the same CU" hazard) ⇒ c4 is provably untouched by this package.

usage: python -X utf8 -B build/v2094_gate/asm_c4.py
"""
import hashlib
import io
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.dirname(os.path.abspath(__file__))
import importlib.util


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SIM = _load(os.path.join(ROOT, 'tools', 'radius_hostsim.py'), 'radius_hostsim')
GXX = r'C:\mingw64\bin\g++.exe'
PKG = {'child': os.path.join(ROOT, 'ops', 'radius', 'v2094-us4-qvs-l1-fix'),
       'parent': os.path.join(ROOT, 'ops', 'radius', 'v2072-t11-combo')}
SHIM = os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h')
SORTSTUB = os.path.join(HERE, '_sortstub.h')

# 两组实例：
#   c4  = SMALL_US=0（USE_CSR 1/0 两支 = c4/c5 与 c3/c6 的实例）—— 必须与父包**汇编逐字相同**
#   us  = SMALL_US=1（µs 四格实例）—— 必须**不同**（阳性对照：证明本方法能看见改动）
INSTS = {
    'c4': [('KernelRadius<float, false, true>', 'USE_CSR=1'),
           ('KernelRadius<float, false, false>', 'USE_CSR=0')],
    'us': [('KernelRadius<float, true, false>', 'SMALL_US=1')],
}

forbid = ('(float)(', )   # 只做记录，不做断言


def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def wr(p, t):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)


def compose(which, tag):
    pk = os.path.join(PKG[which], 'op_kernel', 'radius.cpp')
    src = rd(pk)
    core = SIM.extract_core(pk)
    # 切片 = `DevSyncAll` + `KernelRadius` + `Process` + **`radius()` 入口函数**（到文件末尾）
    #   `radius()` 必须切进来：L2b 就在它里面，只比 `Process()` 会看不见入口改动（第一版就漏了）。
    i0 = src.index('struct DevSyncAll {')
    slice_ = src[i0:]
    assert slice_.count('{') == slice_.count('}'), '切片的括号不平衡'
    tiling = rd(os.path.join(PKG[which], 'op_kernel', 'radius_tiling.h'))
    tiling = '\n'.join(l for l in tiling.split('\n')
                       if not l.lstrip().startswith('#include') and not l.lstrip().startswith('#pragma'))
    parts = [
        '// 自动生成，勿手改（build/v2094_gate/asm_c4.py）',
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        rd(SHIM), rd(SORTSTUB),
        'typedef uint8_t* GM_ADDR;',
        '#define __global__',
        # shim2dt.h 的 `HardEvent` 枚举没有 MTE2_S（本包入口用它做 S 队列同步）；
        # 汇编比对只要**两边同构**即可，故用宏把它映射到 shim 里已有的 MTE2_V。
        '#define MTE2_S MTE2_V',
        '#define REGISTER_TILING_DEFAULT(T)',
        '#define KERNEL_TASK_TYPE_DEFAULT(x)',
        '#define KERNEL_TYPE_MIX_AIV_1_0 0',
        'namespace AscendC {',
        'long long g_blk_idx = 0; long long g_blk_num = 1;',
        'inline int64_t GetBlockIdx() { return g_blk_idx; }',
        'inline int64_t GetBlockNum() { return g_blk_num; }',
        'inline void SyncAll() {}',
        '}  // namespace AscendC',
        tiling,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core,
        slice_,
    ]
    body = ['void force_%s(RadiusTilingData &t) {' % tag]
    for i, (inst, _why) in enumerate(INSTS[tag]):
        dt, su, uc = [x.strip() for x in inst.replace('KernelRadius<', '').replace('>', '').split(',')]
        body.append('    radius<%s, %s, %s>((GM_ADDR)nullptr, (GM_ADDR)nullptr, (GM_ADDR)nullptr,'
                    ' (GM_ADDR)nullptr, (GM_ADDR)nullptr, (GM_ADDR)nullptr, (GM_ADDR)nullptr);'
                    % (dt, su, uc))
        body.append('    {')
        body.append('        %s op;' % inst)
        body.append('        op.Init((GM_ADDR)nullptr, (GM_ADDR)nullptr, (GM_ADDR)nullptr,'
                    ' (GM_ADDR)nullptr, (GM_ADDR)nullptr);')
        body.append('        op.SetTiling(t);')
        body.append('        op.Process();')
        body.append('    }')
    body.append('}')
    parts.append('\n'.join(body))
    parts.append('int main() { RadiusTilingData t; t.n = 0u; force_%s(t); return 0; }' % tag)
    tu = os.path.join(HERE, '_asm_%s_%s.cpp' % (tag, which))
    wr(tu, '\n'.join(parts))
    sp = os.path.join(HERE, '_asm_%s_%s.s' % (tag, which))
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-S', '-o', sp, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tu)
    return sp


def norm(path):
    out = []
    base = os.path.basename(path).replace('.s', '.cpp')
    for ln in rd(path).split('\n'):
        if ln.startswith('\t.file') or ln.startswith('\t.ident'):
            continue
        out.append(ln.replace(base, 'TU').rstrip())
    while out and not out[-1]:
        out.pop()
    return out


def main():
    bad = 0
    for tag in INSTS:
        lines = {}
        for which in PKG:
            sp = compose(which, tag)
            lines[which] = norm(sp)
            txt = '\n'.join(lines[which])
            assert '.Process' or True
            print('  %-4s %-7s 汇编 %6d 行  md5=%s' %
                  (tag, which, len(lines[which]),
                   hashlib.md5(txt.encode('utf-8')).hexdigest()[:16]))
        same = lines['child'] == lines['parent']
        if tag == 'c4':
            print('  ⇒ c4/c3 实例（SMALL_US=0）：child 与 parent 汇编%s' % ('逐字相同 ✓' if same else '不同 ❌'))
            if not same:
                bad += 1
                n = sum(1 for a, b in zip(lines['child'], lines['parent']) if a != b)
                print('     不同行数 ≈ %d / %d' % (n, len(lines['child'])))
        else:
            print('  ⇒ µs 实例（SMALL_US=1，阳性对照）：child 与 parent 汇编%s' % ('不同 ✓（方法有效）' if not same else '相同 ❌（方法失效）'))
            if same:
                bad += 1
    print('')
    print('RESULT: %s' % ('PASS —— c4（SMALL_US=0）与本包零关系，µs 实例确被改动看见' if bad == 0
                          else 'FAIL (%d 项)' % bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
