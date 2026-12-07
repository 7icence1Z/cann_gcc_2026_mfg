# -*- coding: utf-8 -*-
# =====================================================================
# [v1830-c6bin2] `win` 分布实测（bn=40 判题拓扑）+ nbins 扫描
#
# c6 的真实形状（lead 的解析账，2026-11-28）：
#   h = m·πr²/L² ≈ 2、m = 52028、n ≈ 4400、L = 400（本仓 cloud 的坐标范围 [-200,200]）
#   ⇒ 2r/L = 0.00702 ⇒ **r = 1.40**（n=4400 时 win = 22·r ≈ 31 lane，与 lead 的 31 逐位吻合）
#   ⚠️ `win` 只由 (n, r, L, nbins) 决定，**与 m 无关**（m 只决定命中数 h）⇒ 桩里用 m=1000 不失真。
# 用法：python -X utf8 -B build/v1830_win.py [nbins ...]
# =====================================================================
import importlib.util
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
try:
    sys.stdout.reconfigure(errors='replace')
except Exception:
    pass


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ABM = _load(os.path.join(HERE, 'v1830_ab.py'), 'v1830_ab')
AB = ABM.AB
OUTD = os.path.join(HERE, 'v1830_c6bin2')
PKG = ABM.PKG

# ---- c6 真实形状（n≈4400，r=1.4 ⇒ f=2r/L=0.00700）----
C6 = ('c6real-n4400-m1000-k16-r1.4', 4400, 1000, 16, 1.4, 400, False, 18311)
# ---- 旁证：n=8191 同一 f（窗口同量级，块数会到 2）----
C6B = ('c6wide-n8191-m1000-k16-r1.4', 8191, 1000, 16, 1.4, 400, False, 18312)


def compose_nb(tag, nb):
    """与 v1830_ab.compose 相同，只多一条 -DV1830_NB1。"""
    with io.open(ABM.SHIM, 'r', encoding='utf-8') as f:
        shim = f.read()
    with io.open(ABM.DRV2, 'r', encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ABM.SIM.extract_core(os.path.join(PKG, 'op_kernel', 'radius.cpp'))
    fl = ['#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
          '#define V1830_BIN_TRACE 1', '#define V1830_NB1 %d' % nb]
    parts = [
        '// 自动生成，勿手改（build/v1830_win.py）  %s' % tag,
        ABM.SIM.PRELUDE, ABM.SIM.HELPER, ABM.SIM.HALF_REF,
        '\n'.join(fl), shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ABM.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    return exe


def pct(v, q):
    if not v:
        return 0
    k = (len(v) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (k - lo)


def measure(exe, case, bn=40):
    r, e = AB.run(exe, case, os.path.join(OUTD, '_w.txt'), bn=bn)
    wins = [int(t.split()[3]) for t in (e or '').split('\n') if t.startswith('WIN ')]
    nz = sum(1 for g in (e or '').split('\n') if g.startswith('WIN '))
    wins.sort()
    return wins, nz


def main():
    nbs = [int(x) for x in sys.argv[1:]] or [16, 32, 64, 96, 128, 256]
    os.makedirs(OUTD, exist_ok=True)
    ABM.make_drv2()
    print('=' * 104)
    print('[v1830-c6bin2] win 实测：n=4400 / half=400 / r=1.40（f=2r/L=0.0070 ⇒ c6 的稀疏度）、bn=40')
    print('=' * 104)
    print('%-6s %-6s %-28s %-8s %-8s %-8s %-8s %s' %
          ('nbins', 'case', 'win p50/p90/max', 'al_p50', '块数p50', '样本', '解析 31+n/nb', '查询cycle 7(al/64+2)'))
    for nb in nbs:
        exe = compose_nb('w%d' % nb, nb)
        for (name, n, m, k, r, half, ign, seed) in (C6, C6B):
            _nm, case = AB.case_of(name, n, m, 2, k, r, ign=ign, seed=seed, half=half)
            wins, nz = measure(exe, case)
            if not wins:
                print('%-6d %-28s  (无样本：本核没进臂？)' % (nb, name))
                continue
            p50, p90 = pct(wins, 0.5), pct(wins, 0.9)
            al50 = ((int(p50) + 63) // 64) * 64
            blk = (int(p90) + 511) // 512
            ana = 31.0 + n / float(nb)
            cyc = 7.0 * (al50 / 64.0 + 2.0)
            print('%-6d %-28s %-28s %-8d %-8d %-8d %-8.0f %s' %
                  (nb, name, '%d/%d/%d' % (p50, p90, wins[-1]), al50, (int(p50) + 511) // 512,
                   nz, ana, '%.0f' % cyc))
        print('')


if __name__ == '__main__':
    main()
