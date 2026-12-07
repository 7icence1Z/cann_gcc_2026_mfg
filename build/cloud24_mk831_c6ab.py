# -*- coding: utf-8 -*-
"""cloud24_mk831_c6ab.py —— **c6 形状定点 A/B**（本包唯一证据链的关键一环）。

为什么必须自己造这一组用例：
  ① `_suite_vec.py` 的 29 例 `m ≤ 97` ⇒ `segGate = (qs1-qs0)*a.k > 4096` **恒假**
     ⇒ 它只覆盖**整块压实**那条路；而判题 c6 的 `m`（⇒ 每核查询数）若真是几百，
     c6 实际走的是 **32-lane 分段压实**（v647/v648）—— 本地门禁对那条路**零覆盖**。
  ② 本包把 c6 档块宽 512 → 256，会同时改到两条路上的 lane 数
     ⇒ 必须在一个**形状与 c6 同族、且 `segGate` 为真**的用例上做 A（标量链）/ B（向量臂）对拍。

fixture 设计（形状闸逐条核过）：
  n = 8191/8449  ⇒ `armWorth = n·0.109125 − 1400 − 128n/m < 0` ⇒ **不进 cells 臂**（同判题 c6）
  n ≥ 256, 单批, fp32, D=2, k=32 < 64 ⇒ 进 `RadiusGridScan<2,false>`，**命中本包的三元式**（同判题 c6）
  m = 8000 ⇒ 每核 200 条 × k=32 = 6400 > 4096 ⇒ **segGate 真 ⇒ 分段压实**（同判题 c6 若 m 大）
  m = 97   ⇒ 每核 3 条 × 32 ≈ 96 < 4096 ⇒ 整块压实（对照组）

判据：
  A == B       逐字节（每个包内，标量链 vs 向量臂）
  B == B(v810) 逐字节（跨包：块宽是**自由参数**，256 与 512 必须给同一份输出）

用法： python -X utf8 -B build\\cloud24_mk831_c6ab.py [包名...]
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'c6nb_probe', 'v831')   # 自己的目录；不碰门禁的共享草稿目录
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# name, n, m, D, k, r
CASES = [
    ('c6like-seg-sparse', 8191, 8000, 2, 32, 6.0),   # segGate 真（c6 真实路）
    ('c6like-seg-dense',  8191, 8000, 2, 32, 2.0),   # segGate 真 + 稠密
    ('c6like-noseg-m97',  8191,   97, 2, 32, 6.0),   # segGate 假（对照组）
    ('c6like-seg-tail1',  8449, 8000, 2, 32, 6.0),   # 8449 = 256*33+1 ⇒ 尾块 valid=1
]
KEYS = ('gath', 'vec', 'set', 'bar', 'gmsk', 'dc')


def compose(pkg, vec, tag):
    kernel = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    assert os.path.isfile(kernel), kernel
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    parts = [
        '// 自动生成，勿手改（build/cloud24_mk831_c6ab.py）  %s  %s' % (pkg, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (pkg, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (pkg, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (pkg, tag))
    return exe


def stats(err):
    d = {}
    for ln in err.split('\n'):
        for pre in ('STAT ', 'ST2 '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    if '=' in it:
                        k, v = it.split('=')
                        d[k] = v
    return d


def main():
    pkgs = [a for a in sys.argv[1:] if not a.startswith('-')]
    if not pkgs:
        pkgs = ['v810-rowdma2-nof2', 'v831-c6', 'v831b-sabotage']
    exes = {}
    for p in pkgs:
        exes[(p, False)] = compose(p, False, 'A')
        exes[(p, True)] = compose(p, True, 'B')
        print('  编译 OK: %s (A/B 两列)' % p)

    bad_ab = {}
    bad_cross = {}
    baseB = {}
    for (name, n, m, d, k, r) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=False, dtype='f32', seed=seed,
                            same=False, half=400)
        print('== %s   n=%d m=%d D=%d k=%d r=%.1f   (perCore≈%d, perCore*k≈%d, segGate=%s)'
              % (name, n, m, d, k, r, m // 40, (m // 40) * k,
                 'T' if (m // 40) * k > 4096 else 'F'))
        for p in pkgs:
            oA = os.path.join(OUTD, '%s.%s.A.txt' % (p, name))
            oB = os.path.join(OUTD, '%s.%s.B.txt' % (p, name))
            rA, _eA = ab.run(exes[(p, False)], c, oA, 1)
            rB, eB = ab.run(exes[(p, True)], c, oB, 1)
            st = stats(eB)
            if rA is None or rB is None:
                print('  %-18s 运行失败 A=%s B=%s %s'
                      % (p, rA is not None, rB is not None, eB[:120]))
                bad_ab.setdefault(p, []).append(name)
                continue
            ok_ab = (rA == rB)
            if not ok_ab:
                bad_ab.setdefault(p, []).append(name)
            if p == pkgs[0]:
                baseB[name] = rB
                s_cross = '-'
            else:
                ok_cross = (rB == baseB.get(name))
                if not ok_cross:
                    bad_cross.setdefault(p, []).append(name)
                s_cross = 'B==B(%s): %s' % (pkgs[0], ok_cross)
            print('  %-18s A==B: %-5s  %s  | %s'
                  % (p, ok_ab, s_cross,
                     ' '.join('%s=%s' % (k2, st.get(k2, '-')) for k2 in KEYS)))
        print('')

    print('---- 汇总 ----')
    tot = len(CASES) * len(pkgs)
    nbad = sum(len(v) for v in bad_ab.values())
    print('A==B（包内 标量链 vs 向量臂） : %s  (%d/%d 不一致%s)'
          % ('PASS' if nbad == 0 else 'FAIL', nbad, tot,
             '' if not bad_ab else '  ' + '; '.join('%s: %s' % (k, ','.join(v))
                                                   for k, v in bad_ab.items())))
    ncr = sum(len(v) for v in bad_cross.values())
    ncr_tot = len(CASES) * (len(pkgs) - 1)
    print('B==B（跨包 与 %s 逐字节）   : %s  (%d/%d 不一致%s)'
          % (pkgs[0], 'PASS' if ncr == 0 else 'FAIL', ncr, ncr_tot,
             '' if not bad_cross else '  ' + '; '.join('%s: %s' % (k, ','.join(v))
                                                      for k, v in bad_cross.items())))


main()
