# -*- coding: utf-8 -*-
"""`v380-lown` 的**执行探针**：证明低 n 用例不是同义反复。

问题：`build/_suite_vec_lown.py` 判据是「A 列（无向量）与 B 列（向量）逐字节相同」。
     **逐字节相同证明不了"臂真的跑了"** —— 臂没跑（落回标量链）也会相同。
     这正是 `AGENTS.md` 记的「S6 PASS 是同义反复」那口坑。

做法：把 `v380-lown` 的**副本**（`build/devlab/probe/v380probe/radius.cpp`，非交付物）
     在两个进臂门的**函数体第一句**各插一条 `__builtin_trap()`。
     ⇒ 门打开 = 走到 trap = 进程被信号杀死（rc = −4/−11）；
        门关着 = 走标量链 = rc = 0，输出照常。
     于是「n 是否进臂」变成一个**布尔读数**，不需要时间、不受本机 ±7 µs 噪声影响。

预期（这一炮的机制断言）：
    n = 32  → B 不崩（`n < 64`，门关）
    n = 63  → B 不崩（门关）
    n = 64  → B 崩   （新边界，门开）
    n = 96/200/255 → B 崩
    n = 256 → B 崩（老边界，本来就是开的 ⇒ 正向对照，证明 trap 确实有效）
    A 列（不定义 RADIUS_HAVE_VEC）在任何 n 下都不崩 —— 证明 trap 只在向量臂里。

用法： python -B build\\_probe_lown.py
"""
import importlib.util
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
KERNEL = os.path.join(HERE, 'devlab', 'probe', 'v380probe', 'radius.cpp')
OUTD = os.path.join(HERE, 'research', '2dtile', '_probe_lown')
os.makedirs(OUTD, exist_ok=True)
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)


def compose(vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// auto: build/_probe_lown.py (PROBE, 非交付)  %s' % tag,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_probe_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_probe_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: probe %s' % tag)
    print('  编译 OK: _probe_%s.exe' % tag)
    return exe


# (name, n, m, d, k, r, dtype, 期望 B 崩?)
CASES = [
    ('n032-d2-f16',   32, 33, 2, 8, 6.0, 'f16', False),
    ('n063-d2-f16',   63, 33, 2, 8, 6.0, 'f16', False),
    ('n064-d2-f16',   64, 33, 2, 8, 6.0, 'f16', True),
    ('n096-d2-f16',   96, 33, 2, 8, 6.0, 'f16', True),
    ('n200-d2-f16',  200, 33, 2, 8, 6.0, 'f16', True),
    ('n255-d2-f16',  255, 33, 2, 8, 6.0, 'f16', True),
    ('n256-d2-f16',  256, 33, 2, 8, 6.0, 'f16', True),
    ('n200-d3-f32',  200, 33, 3, 8, 6.0, 'f32', True),
    ('n032-d3-f32',   32, 33, 3, 8, 6.0, 'f32', False),
]


def main():
    print('== 执行探针：trap 在 v380-lown 两个进臂门的第一句 ==')
    exA = compose(False, 'A')
    exB = compose(True, 'B')
    bad = 0
    print('')
    for (name, n, m, d, k, r, dt, want_crash) in CASES:
        seed = (hash(name) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=False, dtype=dt, seed=seed,
                            same=False, half=400)
        rA, eA = ab.run(exA, c, os.path.join(OUTD, 'probe.A.%s.txt' % name), 1)
        rB, eB = ab.run(exB, c, os.path.join(OUTD, 'probe.B.%s.txt' % name), 1)
        crashA = rA is None
        crashB = rB is None
        ok = (crashB == want_crash) and (not crashA)
        if not ok:
            bad += 1
        print('  %-13s A:%-9s B:%-9s 期望B=%-6s %s' % (
            name,
            '崩' if crashA else 'rc0',
            '崩' if crashB else 'rc0',
            '崩' if want_crash else 'rc0',
            'OK' if ok else '**不符**'))
    print('')
    print('RESULT: %s   (%d 格不符 / 共 %d)' % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


sys.exit(main())
