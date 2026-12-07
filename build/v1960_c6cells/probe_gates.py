# -*- coding: utf-8 -*-
"""一次性探针：在 v1960 新臂的五个阶段各留一个"标记写"（只写本核第一个槽），
从最终输出里读回最后一个成功的标记号 ⇒ 定位它到底进到哪一步、在哪一步 decline。

标记值（写到 o0[qc0*k]）：
  101 = 过了全部入口闸        202 = x 常驻装载完成
  303 = bbox/分格完成（qcl 就绪） 404 = 逐格过滤循环跑完（含 cnt<=kPack）
  505 = 逐查询写回跑完（函数即将 return true）
  其它（-1/grid 值）= 根本没进（被门拒，回落到既有臂）
用法： python -X utf8 -B build/v1960_c6cells/probe_gates.py
"""
import importlib.util
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v1960-c6-cells', 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, '_out')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

_spec = importlib.util.spec_from_file_location(
    'ab2dt', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ab)
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_probe_%d.txt' % os.getpid())

MARKS = [
    ('        const int64_t n  = a.n;',
     '        RadiusPut(a.o0, a.o1, qc0 * a.k, (int64_t)1, (int64_t)1, w0lo, w0hi, w1lo, w1hi);\n'
     '        const int64_t n  = a.n;'),
    ('        const uint32_t nvu  = ((uint32_t)n + 7u) & ~7u;',
     '        RadiusPut(a.o0, a.o1, qc0 * kk, (int64_t)101, (int64_t)101, w0lo, w0hi, w1lo, w1hi);\n'
     '        const uint32_t nvu  = ((uint32_t)n + 7u) & ~7u;'),
    ('        RadiusC6BuildIdent(qix, radius_c6l::kQm);',
     '        RadiusPut(a.o0, a.o1, qc0 * kk, (int64_t)202, (int64_t)202, w0lo, w0hi, w1lo, w1hi);\n'
     '        RadiusC6BuildIdent(qix, radius_c6l::kQm);'),
    ('            // ---------- 5. 逐格：查询表 → 盒过滤/压实 → 精确复核 → 逐槽落盘 ----------',
     '            RadiusPut(a.o0, a.o1, qc0 * kk, (int64_t)303, (int64_t)303, w0lo, w0hi, w1lo, w1hi);\n'
     '            // ---------- 5. 逐格：查询表 → 盒过滤/压实 → 精确复核 → 逐槽落盘 ----------'),
    ('                const uint32_t ali = ((uint32_t)cnt + 7u) & ~7u;   // cnt ≤ 1024 = 容量',
     '                RadiusPut(a.o0, a.o1, qc0 * kk, (int64_t)404, (int64_t)404, w0lo, w0hi, w1lo, w1hi);\n'
     '                const uint32_t ali = ((uint32_t)cnt + 7u) & ~7u;   // cnt ≤ 1024 = 容量'),
    ('        PipeBarrier<PIPE_ALL>();\n        return true;',
     '        RadiusPut(a.o0, a.o1, qc0 * kk, (int64_t)505, (int64_t)505, w0lo, w0hi, w1lo, w1hi);\n'
     '        PipeBarrier<PIPE_ALL>();\n        return true;'),
]


def main():
    core = ab.SIM.extract_core(KERNEL)
    for (old, new) in MARKS:
        n = core.count(old)
        assert n == 1, 'mark anchor count=%d: %r' % (n, old[:60])
        core = core.replace(old, new, 1)
    # 参照列：把调用行删掉 ⇒ 既有臂
    ref = ab.SIM.extract_core(KERNEL).replace(
        '        if (RadiusQueryCellsLocal<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }',
        '        // [probe] off', 1)

    def build(c, tag):
        with io.open(ab.SHIM, encoding='utf-8') as f:
            shim = f.read()
        with io.open(ab.DRV, encoding='utf-8') as f:
            drv = f.read()
        drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
        parts = [ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
                 'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', c, drv]
        tu = os.path.join(OUTD, '_tu_probe_%s.cpp' % tag)
        with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(parts))
        exe = os.path.join(OUTD, '_probe_%s.exe' % tag)
        p = ab.subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                              capture_output=True, text=True, encoding='utf-8', errors='replace')
        if p.returncode != 0:
            sys.stderr.write((p.stdout or '') + (p.stderr or ''))
            raise SystemExit('compile fail ' + tag)
        return exe

    ex_p = build(core, 'mark')
    ex_r = build(ref, 'ref')
    for (name, n, m, d, k, r, half) in [
            ('k10-n4096-m12288', 4096, 12288, 2, 10, 0.5, 40),
            ('k10-n4096-m12288-b40', 4096, 12288, 2, 10, 0.5, 40)]:
        bn = 40 if name.endswith('b40') else 1
        _nm, case = ab.case_of(name, n, m, d, k, r, dtype='f32', seed=7, half=half)
        rp = ab.run(ex_p, case, os.path.join(OUTD, '_probe_p.txt'), bn)
        rr = ab.run(ex_r, case, os.path.join(OUTD, '_probe_r.txt'), bn)
        if rp[0] is None or rr[0] is None:
            print('%s bn=%d 运行失败 p=%s r=%s' % (name, bn, rp[1], rr[1]))
            continue
        ln = rp[0].decode().split('\n')
        E = int(ln[0])
        o0 = ln[1].split()
        q0 = m * 0 // bn
        print('%-24s bn=%d  E=%d  slot0=%s   STAT=%s' % (name, bn, E, o0[q0 * k], ab.parse_stat(rp[1])))
        print('%-24s        slot0(ref 既有臂)=%s   STAT=%s'
              % ('', rr[0].decode().split('\n')[1].split()[q0 * k], ab.parse_stat(rr[1])))


sys.exit(main())
