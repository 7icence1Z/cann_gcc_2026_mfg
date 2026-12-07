# -*- coding: utf-8 -*-
"""probe_c6ab.py —— c6 档定点 A/B：v870 vs v920 在**真 c6 形状**上逐字节对拍 + 块访问计数。

为什么需要（`AGENTS` §8.5「本地逐位相同先问那条分支跑没跑」）：
  `_golden_cmp` 的 8 个用例全是 cells 形状（不进 `RadiusGridScan` 的 c6 档）；
  `_suite_vec` 的 29 例 `m ≤ 97` ⇒ `segGate = (qs1-qs0)·k > 4096` 恒假，且 fill 小 ⇒ **碰不到多块**。
  本脚本用 `n=8191 / m=8000（每核 200 查）` 造出：
    · 每块 NB=64/256 时 **fill > NB ⇒ 多块循环**（这才是块宽改动真正动到的地方）；
    · `k≥21` 时 `segGate` 真 ⇒ **32-lane 分段压实路**。
  判据：① 每个包 `A(标量链) == B(向量臂)`；② `B(v920) == B(v870)` 逐字节。

用法： python -X utf8 -B build\\c6hit\\probe_c6ab.py
⚠️ 只证语义 + 结构计数，不是时间（本机无 NPU）。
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
OUTD = os.path.join(HERE, '_probe')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

PKGS = ['v870-slim-mech', 'v920-c6']
N, M, D = 8191, 8000, 2
CASES = [
    ('c6-k8-r2.0', 8, 2.0), ('c6-k8-r6.0', 8, 6.0),
    ('c6-k16-r2.0', 16, 2.0),
    ('c6-k32-r2.0', 32, 2.0), ('c6-k32-r6.0', 32, 6.0),
    ('c6-k63-r2.0', 63, 2.0),
    ('c6-k32-m97', 32, 2.0), ('c6-k4-r2.0', 4, 2.0),
]


def compose(pkg, vec):
    tag = '%s_%s' % (pkg, 'B' if vec else 'A')
    exe = os.path.join(OUTD, tag + '.exe')
    tu = os.path.join(OUTD, tag + '.cpp')
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    kp = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    core = ab.SIM.extract_core(io.open(kp, encoding='utf-8', newline='').read())
    parts = ['// 自动生成（build/c6hit/probe_c6ab.py）  ' + tag,
             ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
             'using namespace AscendC;',
             '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
             core, drv]
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: ' + tag)
    return exe


def stats(err):
    d = {}
    for ln in err.split('\n'):
        for pre in ('STAT ', 'ST2 ', 'ST3 '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    if '=' in it:
                        k, v = it.split('=')
                        d[k] = v
    return d


def main():
    ex = {}
    for pkg in PKGS:
        ex[pkg] = (compose(pkg, False), compose(pkg, True))
    print('  编译 OK: ' + ' / '.join('%s(A+B)' % p for p in PKGS))
    print('')
    hdr = '%-14s %5s %6s | %-22s | %-22s | %s' % (
        '用例', 'k', 'seg', 'v920 A==B / B==B(v870)', 'v870 块访问/查', 'v920 块访问/查')
    print(hdr)
    print('-' * len(hdr))
    bad = 0
    for name, k, r in CASES:
        m = 97 if name.endswith('m97') else M
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 11
        _nm, c = ab.case_of(name, N, m, D, k, r, ign=False, dtype='f32', seed=seed,
                            same=False, half=400)
        res, st, blobs = {}, {}, {}
        for pkg in PKGS:
            for col, name2 in ((0, 'A'), (1, 'B')):
                b, e = ab.run(ex[pkg][col], c, os.path.join(OUTD, '%s_%s_%s.txt' % (pkg, col, name)), 1)
                blobs[(pkg, name2)] = b
                st[(pkg, name2)] = stats(e)
        per = float(m) / 40.0
        rows = []
        for pkg in PKGS:
            g = int(st[(pkg, 'B')].get('gath', 0))
            rows.append('%6.2f' % (g / 2.0 / per) if per > 0 else '-')
        seg = 'T' if (per * k) > 4096 else 'F'
        ab_ok = blobs[(PKGS[1], 'A')] == blobs[(PKGS[1], 'B')]
        ab_ok0 = blobs[(PKGS[0], 'A')] == blobs[(PKGS[0], 'B')]
        bb_ok = blobs[(PKGS[0], 'B')] == blobs[(PKGS[1], 'B')]
        if not (ab_ok and ab_ok0 and bb_ok):
            bad += 1
        print('%-14s %5d %6s | A==B %-5s/%s  B==B(v870) %-5s | %s | %s' % (
            name, k, seg, str(ab_ok)[0], str(ab_ok0)[0], str(bb_ok)[0], rows[0], rows[1]))
    print('')
    print('RESULT: %s  (%d 个用例不一致 / 共 %d)' % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    print('注：块访问/查 = Gather 次数/2/每核查询数（DD=2 ⇒ 每块 2 次 Gather）——结构计数，不是时间。')


main()
