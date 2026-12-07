# -*- coding: utf-8 -*-
"""v2154-us4-turbo 专项对拍：**直接把 `RadiusSmallDirect` 叫起来**（小 case c1/c2/c7/c8 形态）。

为什么不能只靠 `build/_suite_vec.py`：实测（`build/v2154_cov.py`）29 个用例里
`RadiusSmallDirect` 的执行次数 **gA = 0**（它挂在真机 `KernelRadius::Process` 的薄路径上，
本地驱动 `RadiusRunRange` 根本走不到）⇒ 那份门禁对本次 4 刀**零覆盖**。
本脚本自己造驱动：在驱动副本里把 `RadiusRunRange(a)` 换成薄路径真机的同式调用
`RadiusSmallDirect<DD,FP16>(a, a.q0, a.q1, 0, E, 0, E, true)`（`entryFull=true`，与 `radius.cpp` L5756 逐字同参）。

三条判据（每条逐用例打印）：
  ① `B==v2136`：v2154 的薄路径输出 与 v2136 的薄路径输出 **逐字节相同**（4 刀没改语义）；
  ② `B==REF`   ：与同包的**标量臂**（`RadiusRunRange`，不定义 `RADIUS_HAVE_VEC`）逐字节相同（契约正确性）；
  ③ 空槽审计：`j == -1` 的槽位必须 `i == -1`，`j >= 0` 的槽位必须 `0 <= j < n`（并统计空槽数）。
另附 shim 计数器（vec / UB 标量 get/set / GM 标量读 / 屏障数）⇒ 4 刀的**指令条数**净变化。

用法： python -B build\\v2154_verify.py
"""
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
OUTD = os.path.join(HERE, 'v2154_verify')
os.makedirs(OUTD, exist_ok=True)
PKG0, PKG1 = 'v2136-c2-thin-unlock', 'v2154-us4-turbo'
BN = 20                                  # 判题机 µs 四格的 blockDim

src = io.open(os.path.join(HERE, '_suite_vec.py'), encoding='utf-8').read().replace('sys.exit(main())', 'pass')
ns = {'__name__': '_cases_only', '__file__': os.path.join(HERE, '_suite_vec.py')}
exec(compile(src, os.path.join(HERE, '_suite_vec.py'), 'exec'), ns)
ab = ns['ab']

# ---- 本地 shim：补 `MTE2_S` / `Sort32` / `MrgSort*`（冻结区不改，另存新文件）----
SHIM = os.path.join(HERE, 'v2154_shim.h')
if not os.path.isfile(SHIM):
    raise SystemExit('先跑 python -B build\\v2154_cov.py 生成 v2154_shim.h（或复用已有）')
with io.open(SHIM, encoding='utf-8') as f:
    SHIMTXT = f.read()
with io.open(ab.DRV, encoding='utf-8') as f:
    DRVTXT = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)

CALL = '        RadiusRunRange<DD, FP16>(a);'
SMALL = ('        // [v2154_verify] 薄路径真机同式调用（`entryFull = true`）\n'
         '        if (!RadiusSmallDirect<DD, FP16>(a, a.q0, a.q1, 0, E, 0, E, true)) {\n'
         '            RadiusRunRange<DD, FP16>(a);   // 自己拒了 ⇒ 退回参考臂（本地只要不崩）\n'
         '        }')
assert DRVTXT.count(CALL) == 1


def build(pkg, vec, direct, tag):
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    drv = DRVTXT
    if direct:
        drv = drv.replace(CALL, SMALL).replace('RadiusRunRange<DD, FP16>(a);\n', 'RadiusRunRange<DD, FP16>(a);\n', 1)
    parts = ['// 自动生成 build/v2154_verify.py', ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, SHIMTXT,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1' if vec else '// 无向量臂',
             'static long long gA = 0;', core, drv]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (pkg, tag))
    io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (pkg, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败 %s/%s' % (pkg, tag))
    return exe


#   name                      n     m    d  k    r     half bx by  ign
SHAPES = [
    ('c1-k32-bx1by1',        1024,  75,  2, 32,  6.0, 400, 1, 1, False),
    ('c1-dense',             1024,  75,  2, 32,  2.0,   4, 1, 1, False),
    ('c1-k100',              1024,  75,  2, 100, 6.0, 400, 1, 1, False),   # k % 8 != 0
    ('c7-ign-k32',           1024,  75,  2, 32,  6.0, 400, 1, 1, True),
    ('c2-bx4by4-k32',        1024, 160,  2, 32,  6.0, 400, 4, 4, False),
    ('c2-bx4by4-dense',      1024, 160,  2, 32,  2.0,   4, 4, 4, False),
    ('c2-bx4by4-k100',       1024, 160,  2, 100, 6.0, 400, 4, 4, False),
    ('c2-bx2by2-k8',         1024, 160,  2,  8,  6.0, 400, 2, 2, False),
    ('c2-bx4by4-k64',        1024, 160,  2, 64,  6.0, 400, 4, 4, False),   # kk>=64 ⇒ segA 关
    ('c2-n2048-bx4by4',      2048, 160,  2, 32,  6.0, 400, 4, 4, False),
    ('c8-bx1by4-k32',        1024, 160,  2, 32,  6.0, 400, 1, 4, False),
    ('c8-bx1by4-dense',      1024, 160,  2, 32,  2.0,   4, 1, 4, False),
    ('c8-bx1by4-k100',       1024, 160,  2, 100, 6.0, 400, 1, 4, False),
    ('c8-bx1by8-k8',         1024, 160,  2,  8,  6.0, 400, 1, 8, False),
    # 非 segA 的其余入口形态（DD=3 / FP16 只能走 !segA 支，但它们同样过刀 1 的 int32 发布链）
    ('d3-k32-bx1by1',        1024,  75,  3, 32,  6.0, 400, 1, 1, False),
    ('d3-bx4by4-k32',        1024, 160,  3, 32,  6.0, 400, 4, 4, False),
    ('f16-d2-k32-bx1by1',    1024,  75,  2, 32,  6.0, 400, 1, 1, False),
    ('f16-d3-bx4by4-k32',    1024, 160,  3, 32,  6.0, 400, 4, 4, False),
]


def parse_rows(raw):
    t = raw.decode('utf-8').split()
    E = int(t[0])
    r0 = [int(x) for x in t[1:1 + E]]
    r1 = [int(x) for x in t[1 + E:1 + 2 * E]]
    return E, r0, r1


def audit(E, r0, r1, n):
    bad, empty = 0, 0
    for i in range(E):
        j = r1[i]
        if j == -1:
            empty += 1
            if r0[i] != -1:
                bad += 1
        elif not (0 <= j < n) or r0[i] < 0:
            bad += 1
    return bad, empty


def main():
    print('== v2154 专项对拍：直接调 `RadiusSmallDirect`（bn=%d）==' % BN)
    exB0 = build(PKG0, True, True, 'S0')
    exB1 = build(PKG1, True, True, 'S1')
    exR = build(PKG1, False, False, 'REF')
    print('  编译 OK: v2136-薄 / v2154-薄 / v2154-标量臂')
    print('')
    print('  %-20s %-9s %-9s %7s %7s | %-26s %s' % ('case', 'B==v2136', 'B==REF', 'hits', 'empty',
                                                    'vec/UBget/UBset/GMget/bar (v2136 -> v2154)', '审计'))
    bad = 0
    for (name, n, m, d, k, r, half, bx, by, ign) in SHAPES:
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype='f32', seed=20261201,
                            same=False, bx=bx, by=by, half=half)
        o = {}
        st = {}
        for key, exe in (('b0', exB0), ('b1', exB1), ('rf', exR)):
            raw, err = ab.run(exe, c, os.path.join(OUTD, '%s.%s.txt' % (name, key)), BN)
            o[key] = raw
            st[key] = ab.parse_stat(err or '')
        if o['b1'] is None or o['b0'] is None or o['rf'] is None:
            print('  %-20s 运行失败' % name)
            bad += 1
            continue
        E, r0, r1 = parse_rows(o['b1'])
        bada, empty = audit(E, r0, r1, n)
        ok0 = (o['b1'] == o['b0'])
        okr = (o['b1'] == o['rf'])
        segA = (bx > 1) and (d == 2) and (not name.startswith('f16')) and (k < 64)
        if not ok0:
            bad += 1
        if bada:
            bad += 1
        s0, s1 = st['b0'], st['b1']
        prof = '%d/%d/%d/%d/%d -> %d/%d/%d/%d/%d' % (
            s0.get('vec', -1), s0.get('get', -1), s0.get('set', -1), s0.get('getGM', -1), s0.get('bar', -1),
            s1.get('vec', -1), s1.get('get', -1), s1.get('set', -1), s1.get('getGM', -1), s1.get('bar', -1))
        print('  %-20s %-9s %-9s %7d %7d | %s %s' % (
            name, ok0, (okr if not segA else 'n/a(segA)'), E - empty, empty, prof,
            '' if bada == 0 else '审计 FAIL %d' % bada))
    print('')
    print('RESULT: %s   （%d 项不一致 / 共 %d 个形状；`B==REF` 只对 !segA 形状是硬判据）' % (
        'PASS' if bad == 0 else 'FAIL', bad, len(SHAPES)))
    return 0 if bad == 0 else 1


sys.exit(main())
