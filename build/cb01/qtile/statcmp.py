# -*- coding: utf-8 -*-
"""build/cb01/qtile/statcmp.py —— 父包 vs 新包的**机器可见调用次数**对比（只在本机 CPU 桩上跑）

目的有三个，都不是性能证据：
  1) 反证隔离：`cells-c4like-k8` 在新包上计数器全 0 ⇒ 要证明**父包也不进 cells 臂**，
     否则那就是我引入的回退（这是最重要的一条：先排除"我把臂改坏了"）。
  2) 机制证据：稠密档下 `sf/wait`（MTE3_V 等待次数）与 `dcCalls`（DMA 次数）应当按"8 条一组"下降，
     而 `gmsk/cmp` 应当**逐字不动**（我一行都没碰内层）。
  3) 逐字节：两个包对同一用例的输出必须完全相同（本脚本独立于七门再证一次）。

用法： python -B build\\cb01\\qtile\\statcmp.py
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))


def _load(path, name):
    sp = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


SIM = _load(os.path.join(ROOT, 'tools', 'radius_hostsim.py'), 'radius_hostsim')
AB = _load(os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'), 'ab2dt')

SHIM = os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h')
DRV = os.path.join(ROOT, 'build', 'research', '2dtile', 'drv.cpp')
OUTD = os.path.join(HERE, 'cov')
os.makedirs(OUTD, exist_ok=True)
AB.CASE = os.path.join(OUTD, '_case.txt')

PARENT = 'v940-c2vec'
NEW = 'v1290-qtile8'


def compose(pkg):
    shim = io.open(SHIM, encoding='utf-8').read()
    drv = io.open(DRV, encoding='utf-8').read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    parts = [
        '// build/cb01/qtile/statcmp.py 生成，勿手改  %s' % pkg,
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        shim, 'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_stat.cpp' % pkg)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_stat.exe' % pkg)
    p = subprocess.run([AB.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % pkg)
    return exe


CASES = [
    ('cells-c4like-k8',       16384,  6144, 2, 8,   6.0, 'f32', False, False, 400),
    ('cells-c4like-k64',      20000,  6000, 2, 64,  6.0, 'f32', False, False, 400),
    ('cells-c4like-dense64',  20000,  6000, 2, 64,  2.0, 'f32', False, False, 4),
    ('qt8-dense-half1-k64',   20000,  6000, 2, 64,  2.0, 'f32', False, False, 1),
    ('cells-c4like-k128',     24576,  6144, 2, 128, 6.0, 'f32', False, False, 400),
]

KEYS = ('gath', 'dcCalls', 'sf', 'wait', 'bar', 'getGM', 'wrmCalls')


def kv(text):
    d = {}
    for ln in text.split('\n'):
        ln = ln.strip()
        for pre in ('ST2 ', 'ST3 '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    k, v = it.split('=')
                    d[k] = int(v)
    return d


def main():
    exP = compose(PARENT)
    exN = compose(NEW)
    print('== statcmp: %s (父) vs %s (新)，都是 B 列，bn=1 ==' % (PARENT, NEW))
    bad = 0
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = AB.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        oP = os.path.join(OUTD, 'stat.%s.P.txt' % name)
        oN = os.path.join(OUTD, 'stat.%s.N.txt' % name)
        rP, eP = AB.run(exP, c, oP, 1)
        rN, eN = AB.run(exN, c, oN, 1)
        if rP is None or rN is None:
            print('  %-22s 运行失败 P=%s N=%s' % (name, str(eP)[:60], str(eN)[:60]))
            bad += 1
            continue
        same_out = (rP == rN)
        if not same_out:
            bad += 1
        a, b = kv(eP), kv(eN)
        diffs = ['%s %d→%d' % (ky, a.get(ky, 0), b.get(ky, 0))
                 for ky in KEYS if a.get(ky) != b.get(ky)]
        inner = ['%s %d→%d' % (ky, a.get(ky, 0), b.get(ky, 0))
                 for ky in ('gmsk', 'cmp') if a.get(ky) != b.get(ky)]
        print('  %s%-22s 输出逐字节相同=%s' % ('OK ' if same_out else '!! ', name, same_out))
        print('      外圈 %s' % ('；'.join(diffs) if diffs else '（无变化 ⇒ 这条用例没进新路径）'))
        print('      内层 %s' % ('；'.join(inner) if inner else 'gmsk/cmp 逐字不动 ✓'))
    print()
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL'))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
