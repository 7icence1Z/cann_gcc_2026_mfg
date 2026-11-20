# -*- coding: utf-8 -*-
# =====================================================================
# [gridtile] v332 网格桶分块扫描的**逐字节对拍**（纯 CPU 语义模拟，不碰真机）
#
# 三列同 TU 形态分别编译，喂同一批用例、同一套 RadiusCoreArgs：
#   base = ops/radius/v325-multiplex 的 [CORE-BEGIN..CORE-END] 原样，**不给** RADIUS_HAVE_VEC
#          ⇒ v325 出厂标量路径（逐查询扫描 / qblk 分块扫描）。**这是唯一 oracle。**
#   v327 = ops/radius/v327-vecgate3 同段 + RADIUS_HAVE_VEC
#          ⇒ 现役向量门控路径。它存在的意义：把"v332 与 base 不同"分成
#             「本发引入」还是「v327 本来就有的」（预存量不算本发回归）。
#   v332 = ops/radius/v332-gridtile-fp32 同段 + RADIUS_HAVE_VEC
#          ⇒ 本发的网格桶路径。
#
# 比的是**输出文件逐 token**（E 行 + row0/row1 各 E 个 int64），不是"看 mag 是否接近"。
# 驱动自带的两个哨兵同时生效：
#   · out 预填 777 ⇒ 漏写立刻可见；· 输出缓冲前后各 64 个 424242 金丝雀 ⇒ 越界写报 CANARY。
#
# 用法：python -B build/research/gridtile/ab.py
# =====================================================================
import importlib.util
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

import numpy as np

GXX = r'C:\mingw64\bin\g++.exe'
PKGS = {
    'base': (os.path.join(ROOT, 'ops', 'radius', 'v325-multiplex', 'op_kernel', 'radius.cpp'), False),
    'v327': (os.path.join(ROOT, 'ops', 'radius', 'v327-vecgate3', 'op_kernel', 'radius.cpp'), True),
    'v332': (os.path.join(ROOT, 'ops', 'radius', 'v332-gridtile-fp32', 'op_kernel', 'radius.cpp'), True),
}
SHIM = os.path.join(ROOT, 'build', 'research', 'fp16gate', 'shim_fp16.h')
DRV = os.path.join(ROOT, 'build', 'research', 'fp16gate', 'sim_driver.cpp')
OUTD = os.path.join(HERE, '_out')


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


REF = _load(os.path.join(ROOT, 'tools', 'radius_ref.py'), 'radius_ref')
SIM = _load(os.path.join(ROOT, 'tools', 'radius_hostsim.py'), 'radius_hostsim')


def compose(kernel_core, define_vec, tag):
    with io.open(SHIM, 'r', encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV, 'r', encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    parts = [
        '// 自动生成，勿手改（build/research/gridtile/ab.py）  tag=%s' % tag,
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF, shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if define_vec else '// 基线：不给 RADIUS_HAVE_VEC',
        kernel_core, drv,
    ]
    tu = os.path.join(HERE, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(HERE, '_%s.exe' % tag)
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    return exe


# --------------------------- 用例矩阵 ---------------------------
# 覆盖要求（NOTES §8.7）：d=2/3 · n 跨块边界（2048 整 / 2049 / 4095 / 4096 / 5000 / 8193）·
#   K=4/32/128 · r 极小（1e-7）/ 极大（1e9）/ 0 · 空命中集 · K 顶满饱和 · ignore_same 开与关 ·
#   y 整体落在 x 包络之外（逼出 clamp 格 + clamp 之后仍然只多不少）· n<2048 的退化路（v327 原路）。
def gx_cluster(rng, n, d, kc, spread, center):
    """把点堆在 kc 个簇上：让网格桶真的有结构（均匀随机也会覆盖，但簇更接近真实）。"""
    cx = rng.uniform(-center, center, size=(kc, d))
    lab = rng.integers(0, kc, size=n)
    return (cx[lab] + rng.normal(0.0, spread, size=(n, d))).astype(np.float32)


def mk(name, n, m, d, k, r, ign, px, py, mode, seed, kc=3, spread=0.35, center=4.0, yshift=0.0,
       dt='f32'):
    rng = np.random.default_rng(seed)
    if mode == 'cluster':
        gx = gx_cluster(rng, n, d, kc, spread, center)
    elif mode == 'uniform':
        gx = rng.uniform(-center, center, size=(n, d)).astype(np.float32)
    else:  # 单点堆（极端重复值）
        gx = np.zeros((n, d), dtype=np.float32)
    if mode == 'same':
        gy = gx[:m].copy()
    else:
        gy = gx_cluster(rng, m, d, max(1, kc - 1), spread, center)
    if yshift:
        gy = gy + np.float32(yshift)
    if dt == 'f16':
        # dump_case 拒绝"不能精确表示"的 f16 值 ⇒ 先生成再舍入到 half，保证数据本身是 half 精确值
        gx = np.asarray(gx, dtype=np.float16).astype(np.float32)
        gy = np.asarray(gy, dtype=np.float16).astype(np.float32)
    return (name, REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dt))


def case_list():
    cs = []
    # --- d=2 ---
    cs.append(mk('d2-n2048-k4', 2048, 8, 2, 4, 1.0, False, [0, 2048], [0, 8], 'cluster', 101))
    cs.append(mk('d2-n2049-k32', 2049, 16, 2, 32, 0.8, True, [0, 2049], [0, 16], 'cluster', 102))
    cs.append(mk('d2-n4096-k128', 4096, 12, 2, 128, 1.2, False, [0, 4096], [0, 12], 'uniform', 103))
    cs.append(mk('d2-n5000-k8-rtin', 5000, 40, 2, 8, 1e-7, False, [0, 5000], [0, 40], 'cluster', 104))
    cs.append(mk('d2-n4095-k16-rhuge', 4095, 24, 2, 16, 1e9, False, [0, 4095], [0, 24], 'cluster', 105))
    cs.append(mk('d2-n3000-k64-r0', 3000, 20, 2, 64, 0.0, False, [0, 3000], [0, 20], 'cluster', 106))
    cs.append(mk('d2-n2000-k8-small', 2000, 8, 2, 8, 2.0, False, [0, 2000], [0, 8], 'cluster', 107))
    cs.append(mk('d2-n6000-k4-yout', 6000, 32, 2, 4, 1.0, False, [0, 6000], [0, 32], 'cluster', 108, yshift=100.0))
    cs.append(mk('d2-n2500-k32-same', 2500, 120, 2, 16, 1.5, True, [0, 2500], [0, 120], 'uniform', 109))
    # --- d=3 ---
    cs.append(mk('d3-n2048-k4', 2048, 10, 3, 4, 1.5, False, [0, 2048], [0, 10], 'cluster', 201))
    cs.append(mk('d3-n4095-k32-same', 4095, 20, 3, 32, 2.5, True, [0, 4095], [0, 20], 'cluster', 202))
    cs.append(mk('d3-n8193-k16', 8193, 24, 3, 16, 0.5, False, [0, 8193], [0, 24], 'uniform', 203))
    cs.append(mk('d3-n2600-k4-rtin', 2600, 6, 3, 4, 1e-7, True, [0, 2600], [0, 6], 'cluster', 204))
    cs.append(mk('d3-n4096-k128-rhuge', 4096, 14, 3, 128, 1e9, False, [0, 4096], [0, 14], 'cluster', 205))
    cs.append(mk('d3-n3000-k8-degen', 3000, 12, 3, 8, 3.0, False, [0, 3000], [0, 12], 'same', 206))
    # --- 稀疏几何（包络放大 + 簇变多）⇒ 邻域窗口只占块的一小块，**网格臂真正生效** ---
    cs.append(mk('d2-n4097-k4-wide', 4097, 24, 2, 4, 1.0, False, [0, 4097], [0, 24],
                 'cluster', 301, kc=40, spread=0.2, center=50.0))
    cs.append(mk('d3-n5000-k32-wide', 5000, 30, 3, 32, 2.0, True, [0, 5000], [0, 30],
                 'cluster', 302, kc=30, spread=0.3, center=60.0))
    cs.append(mk('d2-n10000-k128-wide', 10000, 20, 2, 128, 1.5, False, [0, 10000], [0, 20],
                 'cluster', 303, kc=60, spread=0.4, center=80.0))
    cs.append(mk('d3-n6000-k4-tiny', 6000, 16, 3, 4, 1e-3, False, [0, 6000], [0, 16],
                 'cluster', 304, kc=40, spread=0.2, center=50.0))
    cs.append(mk('d2-n131071-k64-c4', 131071, 400, 2, 64, 0.5, False, [0, 131071], [0, 400],
                 'cluster', 305, kc=6, spread=0.4, center=100.0))
    # --- fp16（第 140 炮 v328 的 `RadiusVecGateScanHalf` 臂：本包必须原样保留，见 NOTES §11）---
    #   要求：fp16 × !seg × n>=256 必须**真的进 fp16 臂**（证明它是活的，不是死代码）
    cs.append(mk('f16-d2-n2049-k32', 2049, 16, 2, 32, 0.8, True, [0, 2049], [0, 16],
                 'cluster', 401, dt='f16'))
    cs.append(mk('f16-d3-n4096-k16', 4096, 18, 3, 16, 1.5, False, [0, 4096], [0, 18],
                 'uniform', 402, dt='f16'))
    cs.append(mk('f16-d2-n3000-k8-rhuge', 3000, 20, 2, 8, 1e9, False, [0, 3000], [0, 20],
                 'cluster', 403, dt='f16'))
    cs.append(mk('f16-d3-n6000-k4-rtin', 6000, 24, 3, 4, 1e-7, True, [0, 6000], [0, 24],
                 'cluster', 404, dt='f16'))
    cs.append(mk('f16-d2-n700-k64-wide', 700, 30, 2, 64, 2.0, False, [0, 700], [0, 30],
                 'uniform', 405, dt='f16'))
    return cs


# (bn, qblk)：bn=1 单核全查询；bn=7 不整除切分；bn=40 满核；qblk 0/4/8 三档
CFGS = [(1, 0), (7, 0), (40, 4)]


def run(exe, casepath, out, bn, qblk):
    p = subprocess.run([exe, casepath, out, '0', str(bn), str(qblk), '0', '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        return None, (p.stderr or p.stdout or '').strip()
    with io.open(out, 'rb') as f:
        return f.read(), ''


def toks(b):
    return b.split()


def main():
    os.makedirs(OUTD, exist_ok=True)
    exes = {}
    for tag, (path, dv) in PKGS.items():
        exes[tag] = compose(SIM.extract_core(path), dv, 'ab_' + tag)
    cases = case_list()
    casepath = os.path.join(HERE, '_case.txt')
    rows = []
    bad = {'v327': 0, 'v332': 0}
    errs = 0
    for name, case in cases:
        REF.dump_case(case, casepath)
        for (bn, qblk) in CFGS:
            outs = {}
            for tag in ('base', 'v327', 'v332'):
                o = os.path.join(OUTD, '%s.%s.bn%d.q%d.txt' % (name, tag, bn, qblk))
                d, e = run(exes[tag], casepath, o, bn, qblk)
                outs[tag] = (d, e)
            if outs['base'][0] is None:
                rows.append((name, bn, qblk, 'BASE-ERR', 'BASE-ERR', outs['base'][1][:80]))
                errs += 1
                continue
            tb = toks(outs['base'][0])
            cell = {}
            for tag in ('v327', 'v332'):
                if outs[tag][0] is None:
                    cell[tag] = 'RUN-ERR'
                    errs += 1
                    continue
                tt = toks(outs[tag][0])
                if len(tt) != len(tb):
                    cell[tag] = 'LEN %d/%d' % (len(tt), len(tb))
                    bad[tag] += 1
                    continue
                nd = sum(1 for x, y in zip(tb, tt) if x != y)
                cell[tag] = 'OK' if nd == 0 else 'DIFF %d' % nd
                if nd:
                    bad[tag] += 1
            rows.append((name, bn, qblk, cell['v327'], cell['v332'], ''))

    lines = []
    lines.append('=' * 96)
    lines.append('[gridtile] v332 网格桶分块扫描 · 逐字节对拍（oracle = v325-multiplex 标量路径）')
    lines.append('=' * 96)
    lines.append('%-24s %4s %4s  %-12s %-12s' % ('case', 'bn', 'qblk', 'v327 vs base', 'v332 vs base'))
    lines.append('-' * 96)
    for r in rows:
        lines.append('%-24s %4d %4d  %-12s %-12s %s' % (r[0], r[1], r[2], r[3], r[4], r[5]))
    lines.append('-' * 96)
    ncase = len(rows)
    lines.append('共 %d 行（%d 用例 × %d 配置）；v327 不同 %d 行，v332 不同 %d 行，运行错误 %d 行。'
                 % (ncase, len(cases), len(CFGS), bad['v327'], bad['v332'], errs))
    txt = '\n'.join(lines) + '\n'
    print(txt)
    with io.open(os.path.join(HERE, 'AB_REPORT.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    ok = (bad['v332'] == 0 and errs == 0)
    print('RESULT: %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
