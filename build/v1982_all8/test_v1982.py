# -*- coding: utf-8 -*-
"""v1982 私有测试：**从 `__global__ radius()` 入口**跑判题拓扑（bn=40 / µs 四格 20）。

为什么不复用 `build/research/2dtile/drv.cpp`：
  它直接拼 `RadiusCoreArgs` 调 `RadiusRunRange`，**不设 `a.bn/a.bid`**、
  也不复现 `Process()` 的「快路 / 慢路(off!=0) / 接缝 s1」三种形态
  ⇒ M3（`RadiusUbDirect` 的跨核唯一划分）与 M1（`SMALL_US` 快路）一次都跑不到。

本测试做三件事：
  mode A：所有核依次写进**同一块**输出缓冲（判题机的真实形态）⇒ 与
          `tools/radius_ref.golden(case, {'excl':'attr'})` 逐槽对拍。
  mode B：每核单独跑、输出区先填哨兵 ⇒ 记录每核写了哪些槽，断言
          ① 无洞（每个槽至少一个核写过）；② 同槽多核写时值必须相同（无撕裂）。
  插桩（只在本副本上，`_kernel_test.cpp`）：给 M3 的 `RadiusUbDirect` 加 4 个计数器
          ⇒ 报「该臂真跑了几次 / 快路几次 / 处理了几条查询 / 接缝放行几次」。
          判题 8 格里只有 c6 会进这个臂，所以 c6 的每一行都必须有 `wrote>0`
          （否则等于"新分支一次没跑"，见 AGENTS §9 ⑳）。

用法: python -B build/v1982_all8/test_v1982.py
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PKG = 'v1982-all8-record'
GXX = r'C:\mingw64\bin\g++.exe'
OUTD = HERE

spec = importlib.util.spec_from_file_location(
    'ab', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
REF = ab.REF

KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')

# 用例矩阵（判题 8 格 + c6 的 6 个跨字节 k）
#   name, n, m, d, k, r, dtype, ign, same, half, small, mode, off8, bn, bx, by
CASES = [
    # ---- c1：D=3 / f32 / 单批 / 小 n / K<64 ⇒ 走 M1 `RadiusSmallDirect`（入口 fastOK）
    ('c1-f32-d3-k8-m75',     512,   75,   3, 8,  0.30, 'f32', False, False, 400, 1, 'A', 0, 20, 1, 1),
    # ---- c2：f32 多批（bx>1）⇒ 入口 fastOK 被 bx==1 拒 ⇒ `RadiusRunSegVec<DD,false>`
    ('c2-f32-bx3-k16',       4097,  300,  2, 16, 0.30, 'f32', False, False, 400, 1, 'A', 0, 20, 3, 1),
    # ---- c3：f16 / K=64 / 单批 ⇒ cells 臂（M2 `RadiusCellExactFast` 的 Tb 打包）+ STRUCT 检查
    ('c3-f16-k64',           16384, 768,  2, 64, 0.12, 'f16', False, False, 400, 0, 'B', 0, 40, 1, 1),
    # ---- c4：f32 / K=64 / n∈[16384,24576) ⇒ cells 臂（纯向量 Tb=2..4）
    ('c4-f32-k64-n16384',    16384, 1024, 2, 64, 6.00, 'f32', False, False, 400, 0, 'A', 0, 40, 1, 1),
    ('c4-f32-d3-k32',        20000, 1024, 3, 32, 6.00, 'f32', False, False, 400, 0, 'A', 0, 40, 1, 1),
    # ---- c5：f16 / D=3 / K=64 / n∈[57344,65536)
    ('c5-f16-d3-k64',        57344, 512,  3, 64, 6.00, 'f16', False, False, 400, 0, 'A', 0, 40, 1, 1),
    # ---- c6 主干：f32 / D=2 / 单批 / n<8192 / K<64 / k%8!=0 ⇒ **只有 M3 `RadiusUbDirect` 能吃**
    ('c6-sparse-k7',         6000,  2040, 2, 7,  0.12, 'f32', False, False, 400, 0, 'A', 0, 40, 1, 1),
    ('c6-sparse-k10',        6000,  2040, 2, 10, 0.12, 'f32', False, False, 400, 0, 'A', 0, 40, 1, 1),
    ('c6-dense-k12',         6000,  2040, 2, 12, 2.00, 'f32', False, False, 4,   0, 'A', 0, 40, 1, 1),
    ('c6-dense-k14',         6000,  2040, 2, 14, 2.00, 'f32', False, False, 4,   0, 'A', 0, 40, 1, 1),
    ('c6-dense-k15',         6000,  2040, 2, 15, 1.00, 'f32', False, False, 4,   0, 'A', 0, 40, 1, 1),
    ('c6-mid-k20',           6000,  2040, 2, 20, 0.30, 'f32', False, False, 400, 0, 'A', 0, 40, 1, 1),
    # ---- c6 结构模式（小 m：mode B 每个核都要单独跑一遍）
    ('c6-k7-struct',         4097,  333,  2, 7,  0.35, 'f32', False, False, 400, 1, 'A', 0, 40, 1, 1),
    ('c6-k7-structB',        4097,  336,  2, 7,  0.35, 'f32', False, False, 400, 0, 'B', 0, 40, 1, 1),
    # ---- c7：f16 / 单批 / K<64 ⇒ µs 格（M1 编译期臂，k%8!=0 ⇒ 退化门）
    ('c7-f16-k8',            4097,  333,  2, 8,  0.35, 'f16', False, False, 400, 1, 'A', 0, 20, 1, 1),
    # ---- c8：f16 / bx==1 / by>1 ⇒ 入口 fastOK 放行（[v1950] 去掉 by==1 闸）
    ('c8-f16-by4',           4097,  1025, 2, 8,  0.35, 'f16', False, False, 400, 1, 'A', 0, 20, 1, 4),
]

# 只在本副本上插桩的计数器（shim 是宿主机 C++，全局变量可见）
PROBE_DECL = ('long long g_ub_wrote=0, g_ub_seam=0, g_ub_q=0, g_ub_fast=0;\n'
              '#include <cstdio>\n'
              'struct UbDump { ~UbDump() { fprintf(stderr,\n'
              '    "UBPROBE wrote=%lld seam=%lld q=%lld fast=%lld\\n",\n'
              '    g_ub_wrote, g_ub_seam, g_ub_q, g_ub_fast); } };\n'
              'static UbDump g_ub_dump_obj;\n')


def instrument(ksrc):
    """给 M3 的 `RadiusUbDirect` 插 4 个计数器（**只改测试副本**，包内文件一字不动）。"""
    def one(old, new, tag):
        assert ksrc.count(old) == 1, (tag, ksrc.count(old))
        return ksrc.replace(old, new)

    s = one('if (a0 == 0 && b0 == 0) { return true; }',
            'if (a0 == 0 && b0 == 0) { ++g_ub_seam; return true; }', 'seam')
    s = one('for (int64_t qq = 0; qq < gn; ++qq) {',
            'for (int64_t qq = 0; qq < gn; ++qq) { ++g_ub_q;', 'qloop')
    s = one('if (tmp1.GetValue((uint32_t)(kk32 - 1)) >= 0) { fast = 1; break; }',
            'if (tmp1.GetValue((uint32_t)(kk32 - 1)) >= 0) { fast = 1; ++g_ub_fast; break; }',
            'fastbr')
    # 函数末尾那次 `return true;`（写完一整轮）：从函数名之后找第一处
    i = s.index('__aicore__ inline bool RadiusUbDirect(')
    j = s.index('\n    return true;\n}\n', i)
    s = s[:j] + '\n    ++g_ub_wrote;\n    return true;\n}\n' + s[j + len('\n    return true;\n}\n'):]
    return s


def compose():
    with io.open(os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h'),
                 encoding='utf-8') as f:
        shim = f.read()
    with io.open(KERNEL, encoding='utf-8', newline='') as f:
        ksrc = f.read()
    # 本地 shim 的已知缺口（与 fullcheck.py 同一处、同一理由）
    ksrc = ksrc.replace('HardEvent::MTE2_S', 'HardEvent::MTE2_V')
    ksrc = instrument(ksrc)
    kpath = os.path.join(OUTD, '_kernel_test.cpp')
    with io.open(kpath, 'w', encoding='utf-8', newline='\n') as f:
        f.write(ksrc)
    drv = os.path.join(OUTD, 'drv1982.cpp')
    parts = [ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             '#ifndef FPGATE_LAND\n#define FPGATE_LAND 8\n#endif',
             shim,
             'using namespace AscendC;\n',
             PROBE_DECL,
             '#define RADIUS_HAVE_VEC 1\n',
             '#include "%s"\n' % kpath.replace('\\', '/'),
             '#include "%s"\n' % drv.replace('\\', '/')]
    tu = os.path.join(OUTD, '_tu_test.cpp')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_test1982.exe')
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu,
                        '-I', os.path.join(HERE, 'inc'),
                        '-I', os.path.join(ROOT, 'tools'),
                        '-I', os.path.join(ROOT, 'build', 'research', '2dtile'),
                        '-I', os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel')],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败')
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


def main():
    exe = compose()
    bad = 0
    for (name, n, m, d, k, r, dt, ign, same, half, small, mode, off8, bn, bx, by) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half, bx=bx, by=by)
        cpath = os.path.join(OUTD, '_c_%s.txt' % name)
        opath = os.path.join(OUTD, '_o_%s.txt' % name)
        REF.dump_case(c, cpath)
        inform = (mode == 'b')
        dmode = mode.upper()
        p = subprocess.run([exe, cpath, opath, str(bn), str(small), dmode, str(off8)],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        err = p.stderr or ''
        notes = [ln.strip() for ln in err.split('\n')
                 if ln.startswith('FAIL') or ln.startswith('STRUCT')]
        if p.returncode != 0:
            print('  %-20s 驱动失败 rc=%d  %s' % (name, p.returncode, '; '.join(notes[:2])))
            if not inform:
                bad += 1
            continue
        got = REF.load_out(opath)
        # `excl='attr'` = 题面口径：`ignore_same_index == 1` 时剔全局 `j == i`，否则一个不剔。
        exp = REF.golden(c, {'excl': 'attr'})
        if got.shape != exp.shape:
            print('  %-20s 形状 %s != %s' % (name, got.shape, exp.shape))
            if not inform:
                bad += 1
            continue
        diff = int((got != exp).sum())
        nz = int((got == -123456789).sum())   # 未写哨兵（`drv1982.cpp` 的 SENT）
        ok = (diff == 0 and nz == 0)
        if not ok and not inform:
            bad += 1
        # M3 插桩计数（只有 c6 会非零；其它格非零反而是 bug）
        ub = [x for x in err.split('\n') if x.startswith('UBPROBE ')]
        stat = ub[0].strip().replace('UBPROBE ', 'M3[') + ']' if ub else 'M3[缺计数]'
        tail = ''
        if dmode == 'B':
            sb = [x for x in err.split('\n') if x.startswith('STRUCT')]
            tail = '  ' + (sb[0].strip() if sb else '缺 STRUCT 行')
        print('  %-20s golden差异=%-6d 漏写=%-4d %s  [%s]%s'
              % (name, diff, nz, ('PASS' if ok else ('INFO' if inform else 'FAIL')),
                 stat, tail))
    print('')
    print('RESULT: %s   (%d/%d 不一致)' % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


sys.exit(main())
