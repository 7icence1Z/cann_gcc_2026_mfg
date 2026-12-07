# -*- coding: utf-8 -*-
"""v1034-seg64pair 的**分支覆盖探针**：这 8 格里到底哪几格真的执行了 segGate 支。

## 为什么必须做
AGENTS §9 ⑳：五道常设门禁全跑 `bn=1`，且它们比的是"A 列（标量链）vs B 列（向量臂）"。
那只能证明"向量臂与标量臂同语义"，**不能证明"我改的那条支真的被跑到"** ——
`v1032-cellgroup` 就是这么五门全绿、而新分支一次没跑的（`FACTS.md` §21）。

## 手法（变异测试，黑盒判定）
- 真核 B 列 = `ops/radius/v1034-seg64pair/op_kernel/radius.cpp`（`RADIUS_HAVE_VEC`）
- 变异 B 列 = 同一份文件，只把本包新增的那一行后面追加 `nh = 0;`
  ⇒ **segGate 支的整条命中取出被清空**，其余每一个字节不动（`!segGate` 支不受影响）。
- 两列跑同一份 case、同一个 `bn=40`：**输出不同 ⇒ 这个 case 真的执行了 segGate 支**；
  完全相同 ⇒ 它走的是 `!segGate` 支，本包改动对它**零影响**。
- 反过来也顺带证明了"配对循环确实在消耗命中"（nh=0 若不影响输出，说明这支对结果无贡献）。

用法: python -X utf8 -B build/spr-ms/_mutprobe.py [bn]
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
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
PKG = os.environ.get('MUT_PKG', 'v1034-seg64pair')
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

BN = int([a for a in sys.argv[1:] if not a.startswith('-')][0]) if any(
    not a.startswith('-') for a in sys.argv[1:]) else 40

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, '_probe')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

ANCHOR = os.environ.get('MUT_ANCHOR', 'auto selp = sel.ReinterpretCast<int64_t>();')
REPL = os.environ.get('MUT_REPL', ANCHOR + ' nh = 0;')


def make_mutant():
    with io.open(KERNEL, encoding='utf-8') as f:
        src = f.read()
    assert src.count(ANCHOR) == 1, '锚点必须唯一，实得 %d' % src.count(ANCHOR)
    mut = src.replace(ANCHOR, REPL)
    mp = os.path.join(OUTD, 'radius_mut.cpp')
    with io.open(mp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(mut)
    print('  变异锚点命中 1 处，变异文件 %d B（原 %d B）' % (len(mut), len(src)))
    return mp


def compose(kern, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kern)
    parts = [
        '// 自动生成，勿手改（build/spr-ms/_mutprobe.py）  %s  bn=%d' % (tag, BN),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    print('  编译 OK: %s' % tag)
    return exe


# name                       n      m     d  k    r    dtype ign  same half   预期
CASES = [
    ('c4like-m6000-k64',    20000,  6000,  2, 64,  6.0, 'f32', False, False, 400),  # ON  9600
    ('c5like-m5100-k64',    61440,  5100,  3, 64,  6.0, 'f16', False, False, 400),  # ON  8128
    ('c6like-m7000-k32',     8192,  7000,  2, 32,  6.0, 'f32', False, False, 400),  # ON  5600
    ('c6like-m7000-k16',     8192,  7000,  2, 16,  6.0, 'f32', False, False, 400),  # OFF 2800
    ('c3like-m1500-k64',    16384,  1500,  2, 64,  6.0, 'f16', False, False, 400),  # OFF 2368
    ('c3like-m1500-k128',   16384,  1500,  2, 128, 6.0, 'f16', False, False, 400),  # ON  4736
    ('c4like-m2000-k64',    24576,  2000,  2, 64,  6.0, 'f32', False, False, 400),  # OFF 3200
    ('c4like-dense64',      20000,  6000,  2, 64,  2.0, 'f32', False, False, 4),    # ON（稠密）
]


def main():
    print('== segGate 支覆盖探针 · bn=%d · %s ==' % (BN, PKG))
    mutpath = make_mutant()
    exR = compose(KERNEL, 'real')
    exM = compose(mutpath, 'mut')
    hit, miss = [], []
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        oR = os.path.join(OUTD, '%s.real.txt' % name)
        oM = os.path.join(OUTD, '%s.mut.txt' % name)
        rR, eR = ab.run(exR, c, oR, BN)
        rM, eM = ab.run(exM, c, oM, BN)
        if rR is None or rM is None:
            print('  %-20s 运行失败 real=%s mut=%s' % (name, (eR or '')[:60], (eM or '')[:60]))
            continue
        percore = -(-m // BN)
        gate = percore * k
        ran = (rR != rM)
        (hit if ran else miss).append(name)
        print('  %-20s perCore*k=%-6d 门=%-3s  执行:%s'
              % (name, gate, 'ON' if gate > 4096 else 'off', 'YES' if ran else 'no'))
    print('')
    print('执行了 segGate 支: %s' % (', '.join(hit) if hit else '(无)'))
    print('未执行           : %s' % (', '.join(miss) if miss else '(无)'))
    return 0 if hit else 1


sys.exit(main())
