# -*- coding: utf-8 -*-
"""v549 的**布局零位移**实测：`RadiusGridScan` 里 `ubEnd` 在 v545 与 v549 是否逐字节相同。

为什么值得单独测
----------------
v549 把表从 `oIXB` 搬到 `oIX`。两个槽同为 `NB*4 B`、都按 64 B 上取整 ⇒ **手算**后续偏移（oRAW/oRAWH/oQY*/ubEnd）应一字不差。
但"手算"在本项目已经咬过人（第 164 炮的体积税、v378 的布局假设），所以这里**直接量**：
在两颗内核的 `const uint32_t ubEnd = cur;` 之后各插一条 `fprintf(stderr, "UBEND %u\n", ubEnd);`，
同一组形状跑两遍，逐值对比。UB 槽是编译期常量算术 ⇒ 这组数就是真机上的数（与 pipe 实现无关）。

用法： python -X utf8 -B build\\_v549_ubend.py
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
OUTD = os.path.join(HERE, '_v549_ubend')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

ANCHOR = ("    const uint32_t oQFL = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);\n"
          "    const uint32_t ubEnd = cur;\n")
MARK = ("    const uint32_t oQFL = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);\n"
        "    const uint32_t ubEnd = cur;\n"
        "    fprintf(stderr, \"UBEND %u OIX %u OIXB %u\\n\", (unsigned)ubEnd, (unsigned)oIX, (unsigned)oIXB);\n")


def once(s, a, b, tag):
    n = s.count(a)
    assert n == 1, ('锚点不唯一: %s count=%d' % (tag, n))
    return s.replace(a, b)


def build(pkg, tag):
    src = io.open(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'),
                  encoding='utf-8', newline='').read()
    ker = once(src, ANCHOR, MARK, '%s ubEnd' % pkg)
    os.makedirs(OUTD, exist_ok=True)
    kp = os.path.join(OUTD, 'radius_%s.cpp' % tag)
    io.open(kp, 'w', encoding='utf-8', newline='').write(ker)
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    parts = [
        '// 自动生成，勿手改（build/_v549_ubend.py） %s + ubEnd 探针' % pkg,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        ab.SIM.extract_core(kp), drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % pkg)
    return exe


# 覆盖四个模板实例：fp32/fp16 x DD=2/3；再各取 NB=2048 与 NB=512(k<64, 仅 DD=2 fp32)
CASES = [
    ('f32-d3-n1025-k32', 1025, 75, 3, 32, 'f32', 1, 1),
    ('f16-d3-n1025-k32', 1025, 75, 3, 32, 'f16', 1, 1),
    ('f32-d2-n1025-k8',  1025, 75, 2,  8, 'f32', 1, 1),
    ('f32-d2-n1025-k64', 1025, 75, 2, 64, 'f32', 1, 1),
    ('f16-d2-n1025-k8',  1025, 75, 2,  8, 'f16', 1, 1),
    ('f16-d3-n2048-k64', 2048, 75, 3, 64, 'f16', 1, 1),
]


def ubends(exe, name, n, m, d, k, dt, bx, by):
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    _nm, c = ab.case_of(name, n, m, d, k, 6.0, dtype=dt, seed=seed, bx=bx, by=by, half=400)
    o = os.path.join(OUTD, '%s.out.txt' % name)
    raw, err = ab.run(exe, c, o, 1, 0, 0)
    if raw is None:
        return None, err[:200]
    vals = []
    for ln in err.split('\n'):
        if ln.startswith('UBEND '):
            f = ln.split()
            vals.append((int(f[1]), int(f[3]), int(f[5])))
    return sorted(set(vals)), ''


def main():
    print('== 布局零位移实测：v545 vs v549 的 RadiusGridScan ubEnd ==')
    e5 = build('v545-segvec2', 'v545')
    e9 = build('v549-ubdeep', 'v549')
    print('  两颗内核编译 OK')
    print('')
    print('  %-20s %-30s %-30s %s' % ('case', 'v545 (ubEnd,oIX,oIXB)', 'v549 (ubEnd,oIX,oIXB)', '判定'))
    all_ok = True
    for (name, n, m, d, k, dt, bx, by) in CASES:
        a, ea = ubends(e5, name, n, m, d, k, dt, bx, by)
        b, eb = ubends(e9, name, n, m, d, k, dt, bx, by)
        if a is None or b is None:
            print('  %-20s 运行失败 %s %s' % (name, ea, eb))
            all_ok = False
            continue
        ok = (a == b)
        all_ok = all_ok and ok
        note = ''
        if not a:
            note = '  （GridScan 未进入：该形状被 F2 桶臂接走）'
        elif a[0][0] >= 188 * 1024:
            note = '  （超 188 KB 闸 ⇒ GridScan 会 return false）'
        print('  %-20s %-22s %-22s %s%s'
              % (name, str(a), str(b), 'IDENTICAL' if ok else 'DIFF', note))
    print('')
    print('RESULT: %s' % ('ubEnd 全部逐字节相同 ⇒ 布局零位移成立' if all_ok else '有差异 ⇒ 布局被动了'))
    return 0


sys.exit(main())
