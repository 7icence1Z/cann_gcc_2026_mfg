# -*- coding: utf-8 -*-
"""[v392-uballfast] 活性探针：证明"整包常驻 UB + 256 点段内早退"这条新路**真的在执行**，
并且量出"每条查询实际扫了几段"（= 早退粒度赢了没有）。

为什么需要：`_suite_vec.py` 的 A==B 只能证明"新路与标量链逐字节相同"，**证明不了新路被走到**
（`n > NB` 时它会整段回退，A==B 照样 True）。本项目已经有两次"双门全绿仍判负"的学费
（v383/v384），所以任何新路都必须有一条"它真的跑了"的读数。

做法：不改任何包内文件，借 2dtile 脚手架把两个包各自的 **B 列**（定义 RADIUS_HAVE_VEC）编出来，
直接读桩打到 stderr 的计数器，按 4 个量对比：

  cmp  = CompareScalar 调用数   ⇒ 基线 = 每条查询 × 每块 1 次；新路 = 每条查询 × 每**段** 1 次
  vec  = 向量指令调用数         ⇒ 同上（每段 7 条：Adds/Mul/Adds/Mul/Add[/Adds/Mul/Add]）
  dcc  = DataCopy(GM->UB) 次数  ⇒ 基线 = 块数；新路 = 每轮 1 次（全量）
  get/set = 标量 UB 读写次数

读法：
  * 稀疏格（r=6.0，K 填不满）⇒ 新路的 cmp/查询 应 ≈ 5（n=1025 时 ceil(1025/256)），基线 = 1
    ⇒ 说明**分段真的发生了**；
  * 稠密格（r=2.0 且 half=4，K 在头几个点就满）⇒ 新路的 cmp/查询 应 ≈ 1（远小于 5）
    ⇒ 说明**段内早退真的生效了**。

用法： python -X utf8 -B build\\_v392_uballfast_probe.py
"""
import importlib.util
import io
import os
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'research', '2dtile', '_v392probe')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

PKGS = ['v373-ntab', 'v392-uballfast']


def compose(pkg, tag):
    kernel = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    assert os.path.isfile(kernel), kernel
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    parts = ['// 自动生成（build/_v392_uballfast_probe.py）  %s' % pkg,
             ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core, drv]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % pkg)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % pkg)
    import subprocess
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % pkg)
    return exe


# 用例：全部 bx=by=1、n<=2048（新路能吃的形态）。m 取小值让每核读数干净。
CASES = [
    # name                n     m    d  k    r      dtype  ign  same half
    ('sparse-d3-n1025',  1025,  97,  3, 8,   6.0,   'f32', 0, 0, 400),
    ('dense-d3-n1025',   1025,  97,  3, 8,   2.0,   'f32', 0, 0, 4),
    ('sparse-d2-n2048',  2048,  33,  2, 8,   6.0,   'f32', 0, 0, 400),
    ('dense-d2-n2048',   2048,  33,  2, 8,   2.0,   'f32', 0, 0, 4),
    ('ign-d3-n1025',     1025, 1025, 3, 8,   6.0,   'f32', 1, 1, 400),
    ('f16-sparse-n1025', 1025,  97,  3, 32,  6.0,   'f16', 0, 0, 400),
    ('f16-dense-n1025',  1025,  97,  3, 32,  2.0,   'f16', 0, 0, 4),
    # n > 2048：新路应整段回退 ⇒ 两包读数必须**逐项相同**
    ('n4097-d3-k8',      4097,  40,  3, 8,   6.0,   'f32', 0, 0, 400),
]
def parse_all(err):
    """drv.cpp 把计数器打在 STAT/ST2/ST3 三行里；ab2dt.parse_stat 只认 STAT/GATE ⇒ 这里自己解析。"""
    d = {}
    for ln in (err or '').split('\n'):
        for pre in ('STAT ', 'ST2 ', 'ST3 ', 'GATE '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    if '=' in it:
                        k, v = it.split('=', 1)
                        try:
                            d[k] = int(v)
                        except ValueError:
                            pass
    return d


def main():
    print('== [v392-uballfast] 活性探针（两包 B 列，桩计数器对比）==')
    exe = {p: compose(p, p) for p in PKGS}
    print('')
    print('  用例               核  |  基线 v373  : cmp/查询  vec/查询  dcc | 新路 v392 : cmp/查询 '
          'vec/查询  dcc | 段/查询')
    print('  ' + '-' * 118)
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt, seed=seed,
                            same=bool(same), half=half)
        row = {}
        for p in PKGS:
            out = os.path.join(OUTD, '%s.%s.txt' % (p, name))
            rr, err = ab.run(exe[p], c, out, 1)
            if rr is None:
                raise SystemExit('运行失败 %s %s: %s' % (p, name, err))
            row[p] = parse_all(err)
        b = row['v373-ntab']
        v = row['v392-uballfast']
        mq = float(m)
        print('  %-18s %2d | %9.2f %9.1f %4d | %9.2f %9.1f %4d | %5.2f'
              % (name, m,
                 b['cmp'] / mq, b['vec'] / mq, b['dcCalls'],
                 v['cmp'] / mq, v['vec'] / mq, v['dcCalls'],
                 v['cmp'] / mq))
    print('')
    print('  判读：① 稀疏格 新路 cmp/查询 ≈ ceil(n/256) 而基线 = 1 ⇒ **分段已生效**;')
    print('        ② 稠密格 新路 cmp/查询 ≪ ceil(n/256) ⇒ **段内早退已生效**;')
    print('        ③ n>2048 的格 两包四项全等 ⇒ **整段回退是构造性 no-op**。')
    return 0


sys.exit(main())
