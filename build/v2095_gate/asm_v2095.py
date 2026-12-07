#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Proof-by-codegen for the v2095 combo: **the non-µs instances are byte-for-byte T2's image**.

Three packages, three instance tags:

    child  = ops/radius/v2095-combo-qbt-us4   (T2 + T4−L2a)
    t2     = ops/radius/v2091-f1-qbt-csr      (T2 only; T18 judge-verified 8/8)
    parent = ops/radius/v2072-t11-combo       (clean baseline)

Claims (each asserted):
  * c4c5  `KernelRadius<float,false,true>`  : child == t2   (⇒ c4/c5 see **exactly** T2's machine code;
                                                             T4's L2c/q-vs live in RadiusSmallDirect which is
                                                             never instantiated when SMALL_US==0, and the
                                                             V2093_QVPROBE block is #ifdef'd off)
  * c3c6  `KernelRadius<float,false,false>` : child == t2   (same argument, USE_CSR=0 ⇒ no CSR call)
  * us    `KernelRadius<float,true,false>`  : child != t2   (positive control: SMALL_US==1 DOES see T4)
  * all three                               : child != parent (instrument sensitivity — the CSR hunk alone
                                                             changes every TU, because RadiusGlobalCSR is
                                                             explicitly instantiated at namespace scope)

Why this is the right instrument for c4/c5: the local shim's `SyncAll` is a no-op and the 40 blocks run
serially, so a behavioural CPU run of `RadiusGlobalCSR` proves nothing; identical `-O2 -S` output does.

usage: python -X utf8 -B build/v2095_gate/asm_v2095.py
"""
import hashlib
import importlib.util
import io
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.dirname(os.path.abspath(__file__))


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SIM = _load(os.path.join(ROOT, 'tools', 'radius_hostsim.py'), 'radius_hostsim')
GXX = r'C:\mingw64\bin\g++.exe'
PKG = {'child': os.path.join(ROOT, 'ops', 'radius', 'v2095-combo-qbt-us4'),
       't2': os.path.join(ROOT, 'ops', 'radius', 'v2091-f1-qbt-csr'),
       'parent': os.path.join(ROOT, 'ops', 'radius', 'v2072-t11-combo')}
SHIM = os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h')
SORTSTUB = os.path.join(ROOT, 'build', 'v2094_gate', '_sortstub.h')   # 只读复用

INSTS = {
    'c4c5': [('KernelRadius<float, false, true>', 'SMALL_US=0 ∧ USE_CSR=1')],
    'c3c6': [('KernelRadius<float, false, false>', 'SMALL_US=0 ∧ USE_CSR=0')],
    'us': [('KernelRadius<float, true, false>', 'SMALL_US=1')],
}
# tag -> [(which_a, which_b, must_be_equal, why)]
CLAIMS = {
    'c4c5': [('child', 't2', True, 'c4/c5 = T2 的机器码'),
             ('child', 'parent', False, '仪器灵敏度（CSR hunk 必改）')],
    'c3c6': [('child', 't2', True, 'c3/c6 = T2 的机器码（T4 在 SMALL_US=0 下不出现）'),
             ('child', 'parent', False, '仪器灵敏度')],
    'us': [('child', 't2', False, '阳性对照：µs 实例确被 T4 改动看见'),
           ('child', 'parent', False, '仪器灵敏度')],
}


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
    i0 = src.index('struct DevSyncAll {')
    slice_ = src[i0:]
    assert slice_.count('{') == slice_.count('}'), '切片的括号不平衡'
    tiling = rd(os.path.join(PKG[which], 'op_kernel', 'radius_tiling.h'))
    tiling = '\n'.join(l for l in tiling.split('\n')
                       if not l.lstrip().startswith('#include') and not l.lstrip().startswith('#pragma'))
    parts = [
        '// 自动生成，勿手改（build/v2095_gate/asm_v2095.py）',
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        rd(SHIM), rd(SORTSTUB),
        'typedef uint8_t* GM_ADDR;',
        '#define __global__',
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
        s = ln.lstrip()
        if s.startswith('.file') or s.startswith('.ident'):
            continue
        out.append(ln.replace(base, 'TU').rstrip())
    while out and not out[-1]:
        out.pop()
    return out


def main():
    bad = 0
    for tag in INSTS:
        lines = {}
        hs = {}
        for which in PKG:
            sp = compose(which, tag)
            lines[which] = norm(sp)
            txt = '\n'.join(lines[which])
            hs[which] = hashlib.md5(txt.encode('utf-8')).hexdigest()[:16]
            print('  %-5s %-7s 汇编 %6d 行  md5=%s' % (tag, which, len(lines[which]), hs[which]))
        for a, b, want_eq, why in CLAIMS[tag]:
            eq = lines[a] == lines[b]
            mark = '✓' if eq == want_eq else '❌'
            print('    %-5s vs %-6s %-4s （应%s）  %s — %s'
                  % (a, b, '逐字相同' if eq else '不同', '相同' if want_eq else '不同', mark, why))
            if eq != want_eq:
                bad += 1
                if len(lines[a]) == len(lines[b]):
                    n = sum(1 for x, y in zip(lines[a], lines[b]) if x != y)
                    print('      不同行数 ≈ %d / %d' % (n, len(lines[a])))
        print('')
    print('RESULT: %s' % ('PASS —— c4/c5 与 c3/c6 的实例 = T2 的机器码；µs 实例确被 T4 看见；仪器有灵敏度'
                          if bad == 0 else 'FAIL (%d 项)' % bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
