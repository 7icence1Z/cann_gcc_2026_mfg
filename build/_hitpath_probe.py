# -*- coding: utf-8 -*-
"""v714 命中链（整块压实 + 掩码自清位）的补充用例 + 黄金参照 + 分支活跃性对照。

为什么 29 例门禁**不够**：
  ① 门禁只做 A 列（标量链）vs B 列（向量臂）**逐字节对拍** —— 两列一起错时它照样 PASS，
     而本包改的是**语义实现方式**（自己那一位改成在掩码里清掉），必须再对一次**黄金参照**；
  ② 29 例里 `bn=1 ⇒ qs0=0, qs1=m` ⇒ `segGate = m*k > 4096`。只有 `fullk8-d2-n4097`(m=4097)
     与 `ign-d2-n1025`(m=1025,k=16) 这两格同时满足 `DD==2 ∧ !FP16 ∧ segGate`
     ⇒ 新支的覆盖只有 2 例，且**命中数全是 1/0/顶满**这几种极端，没有 1/2/3/5 这种跨 32 B 的中间态，
     也没有"自己恰好是第一个/最后一个槽"的构造用例。
  ③ 门禁不证明新支**跑过**（不进去也 PASS）。本脚本带 `--control`：把自清位改成 MSB（错的位序）
     再跑一遍，**必须与 A 列不一致** —— 不一致才证"新支真的在跑"，且证位序是 LSB-first。

用法：
  python -B build\\_hitpath_probe.py            # 主判据：A==B 且 A==golden
  python -B build\\_hitpath_probe.py --control  # 活跃性对照：MSB 位序必须 DIFF（预期 FAIL）
输出：build/_hitpath_probe/ 下的 A/B dump（只读 ab2dt / radius_ref，不改任何既有脚本）。
"""
import importlib.util
import io
import os
import re
import shutil
import subprocess
import sys

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
PKG = 'v714-hitdma'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL
CONTROL = '--control' in sys.argv

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, '_hitpath_probe')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# 黄金参照用的语义格：题面字面值（excl='attr' = ignore_same 为真时按**全局号**剔 j==i）。
CELL = dict(ab.REF.DEFAULT_CELL, excl='attr')


def compose(vec, tag, src):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(src)
    parts = [
        '// 自动生成，勿手改（build/_hitpath_probe.py）  %s  %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (PKG, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (PKG, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (PKG, tag))
    print('  编译 OK: %s_%s.exe' % (PKG, tag))
    return exe


def rows(raw, E):
    v = [int(t) for t in raw.decode('utf-8').split()]
    assert v and v[0] == E, 'dump 首行 E=%r != %d' % (v[:1], E)   # drv.cpp L195 先写一行 E
    v = v[1:]
    assert len(v) == 2 * E, 'dump 长度 %d != 2E=%d' % (len(v), 2 * E)
    return v[:E], v[E:]


def gold_rows(c):
    E = int(c.y.shape[0]) * int(c.k)
    g = ab.REF.golden(c, CELL).reshape(2, E)
    return [int(t) for t in g[0]], [int(t) for t in g[1]]


# ---------------------------------------------------------------- 构造用例
def mk(name, gx, gy, r, k, ign):
    """裸构造：调用方自己给点集（用于钉死"自己落在第几个槽"这种几何）。"""
    gx = np.ascontiguousarray(gx, dtype=np.float32)
    gy = np.ascontiguousarray(gy, dtype=np.float32)
    n, m = int(gx.shape[0]), int(gy.shape[0])
    # 新支的进入条件（bn=1 时 qs0=0, qs1=m）：DD==2 ∧ !FP16 ∧ m*k > 4096
    assert gx.shape[1] == 2, name
    assert m * k > 4096, '%s: m*k=%d 不够 4096 ⇒ 新支不进' % (name, m * k)
    c = ab.REF._mk_case(gx, gy, r, k, [0, n], [0, m], ignore_same=ign, dtype='f32')
    return name, c


def mk_cloud(name, n, m, k, r, seed, ign=False, same=False, half=400):
    rng = np.random.default_rng(seed)
    gx = ab.cloud(rng, n, 2, half)
    if same:
        assert n == m, name
        gy = gx.copy()
    else:
        gy = ab.cloud(rng, m, 2, half)
    return mk(name, gx, gy, r, k, ign)


def cluster(h, n=4097, m=1050, k=8, ign=False, self_at=None, r=0.6):
    """x[0..h-1] 挤在原点附近、其余甩到 (100,100)；y[0] 钉在原点。

    h 个点到 y[0] 的距离只有 0(自己) 与 0.5(其余)，r=0.6 ⇒ 命中恰好 h 个、j 升序。
    self_at=lane 表示 y[0] 就是 x[lane]（用来把"自己"钉到第 0 / 最后 一个命中槽）。
    """
    gx = np.zeros((n, 2), dtype=np.float32)
    gy = np.zeros((m, 2), dtype=np.float32)
    for j in range(n):
        if j < h:
            gx[j] = (0.5, 0.0)
        else:
            gx[j] = (100.0 + 0.5 * (j - h), 100.0)
    if self_at is not None:
        gx[self_at] = (0.0, 0.0)
    else:
        gx[0] = (0.0, 0.0)
    gy[0] = (0.0, 0.0)
    gy[1:] = (1000.0, 1000.0)          # 其余查询全空 ⇒ 顺带覆盖"零命中"
    return gx, gy


def build_cases():
    C = []
    # ① 命中数 1/2/3/5：跨 16 B/32 B 边界（2 槽 = 32 B，是落盘对齐的关键刻度）
    for h in (1, 2, 3, 5):
        gx, gy = cluster(h)
        C.append(mk('straddle-h%d' % h, gx, gy, 0.6, 8, False))
    # ② 自剔除恰好命中"第一个槽"：y[0]=x[0]，邻居在第 2 槽 ⇒ 清位后第 0 槽必须是邻居
    gx, gy = cluster(2, self_at=0)
    C.append(mk('self-first', gx, gy, 0.6, 8, True))
    # ③ 自剔除恰好命中"最后一个槽"：self 在 lane 3、前面 3 个邻居 ⇒ 自己是第 4 个命中
    gx, gy = cluster(4, self_at=3)
    C.append(mk('self-last', gx, gy, 0.6, 8, True))
    # ④ self 落在 K 窗口之外（第 12 个命中，K=8）：清位不许扰动前 8 槽的按序截断
    gx, gy = cluster(12, self_at=11)
    C.append(mk('self-beyond-k', gx, gy, 0.6, 8, True))
    # ⑤ r=0：同点集 + ign 开 ⇒ 每个查询只命中自己、被清 ⇒ 整段空；
    #    ign 关 ⇒ 每个查询恰好 1 个命中（自己）落第 0 槽。
    #    这两格是"清位"最强的判别器：清错位会整段错。
    C.append(mk_cloud('ign-r0-on', 1050, 1050, 8, 0.0, 9001, ign=True, same=True))
    C.append(mk_cloud('ign-r0-off', 1050, 1050, 8, 0.0, 9001, ign=False, same=True))
    C.append(mk_cloud('r0-sparse', 4097, 600, 8, 0.0, 9002))
    # ⑤b 同点集 + ign 开 + r>0：**自己落在后面第 1/2 个 x 块**（NB=2048）
    #     ⇒ 直接检验「自己不在本块时 g==i 结构上不可能」这条免判依据；
    #     n=4097 的尾块只有 1 个点、n=4100 的尾块只有 4 个点（尾块里自己恰是唯一/前几个点）。
    C.append(mk_cloud('ign-same-n2049', 2049, 2049, 8, 6.0, 9101, ign=True, same=True))
    C.append(mk_cloud('ign-same-n4097', 4097, 4097, 8, 6.0, 9102, ign=True, same=True))
    C.append(mk_cloud('ign-same-n4100', 4100, 4100, 8, 6.0, 9103, ign=True, same=True))
    # ⑥ n × k 扫：n 要跨 NB（k<64 ⇒ NB=512；k>=64 ⇒ NB=2048）的整块/尾块
    for n in (2049, 4097, 16385):
        for k in (8, 64, 128):
            m = {8: 600, 64: 100, 128: 40}[k]
            C.append(mk_cloud('n%d-k%d' % (n, k), n, m, k, 6.0, 7000 + n + k))
    # ⑦ 顶满 K / 稠密：命中数 >> K ⇒ 按扫描序截断首 K（压实必须保序）
    C.append(mk_cloud('allhit-k64', 4097, 1050, 64, 100.0, 8001, half=4))
    C.append(mk_cloud('allhit-k128', 4097, 1050, 128, 100.0, 8002, half=4))
    C.append(mk_cloud('dense-k8', 4097, 1050, 8, 2.0, 8003, half=4))
    # ⑧ 零命中（y 整体平移出界）
    rng = np.random.default_rng(8004)
    gx = ab.cloud(rng, 4097, 2, 400)
    gy = (ab.cloud(rng, 1050, 2, 400) + np.float32(1000.0)).astype(np.float32)
    C.append(mk('zero-hit', gx, gy, 6.0, 8, False))
    return C


def main():
    cases = build_cases()
    print('== v714 命中链补充用例  (%d 个 × 2 列 + 黄金参照) ==' % len(cases))
    if CONTROL:
        txt = io.open(KERNEL, encoding='utf-8').read()
        pat = r'mkw\.SetValue\(wi, mkw\.GetValue\(wi\) & ~\(1u << \(\(uint32_t\)selfLane & 31u\)\)\);'
        rep = ('mkw.SetValue(wi, mkw.GetValue(wi) & ~(1u << ((31u - ((uint32_t)selfLane & 31u)) & 31u)));'
               '  // [CONTROL] 故意用 MSB 位序')
        txt2, cnt = re.subn(pat, rep, txt)
        assert cnt == 1, '对照补丁没打上（cnt=%d）' % cnt
        src = os.path.join(OUTD, '_kernel_control.cpp')
        with io.open(src, 'w', encoding='utf-8', newline='\n') as f:
            f.write(txt2)
        print('  [对照] 自清位改成 MSB 位序 ⇒ 预期 ign 用例 DIFF')
        exA = compose(False, 'cA', KERNEL)
        exB = compose(True, 'cB', src)
        cases = [c for c in cases if c[0].startswith(('self-', 'ign-'))]
    else:
        exA = compose(False, 'A', KERNEL)
        exB = compose(True, 'B', KERNEL)

    bad, diff, ok = 0, 0, 0
    for (name, c) in cases:
        oA = os.path.join(OUTD, '%s.%s.A.txt' % (PKG, name))
        oB = os.path.join(OUTD, '%s.%s.B.txt' % (PKG, name))
        rA, eA = ab.run(exA, c, oA, 1)
        rB, eB = ab.run(exB, c, oB, 1)
        if rA is None or rB is None:
            print('  %-16s 运行失败 A=%s B=%s' % (name, eA, eB))
            bad += 1
            continue
        same = (rA == rB)
        if CONTROL:
            if not same:
                diff += 1
                print('  %-16s A==B: False  <== 对照生效（新支确实在跑）' % name)
            else:
                print('  %-16s A==B: True   <== 对照**没**生效（新支没跑，或位序无关）' % name)
            continue
        others = []
        if not same:
            lim = min(len(rA), len(rB))
            p = next((t for t in range(lim) if rA[t] != rB[t]), lim)
            others.append('A!=B @%d' % p)
            bad += 1
        r0a, r1a = rows(rA, len(c.y) * c.k)
        g0, g1 = gold_rows(c)
        gok = (r0a == g0 and r1a == g1)
        if not gok:
            ndiff = sum(1 for t in range(len(g0)) if r0a[t] != g0[t]) + \
                    sum(1 for t in range(len(g1)) if r1a[t] != g1[t])
            others.append('A!=golden (%d elem)' % ndiff)
            bad += 1
        if not others:
            ok += 1
        print('  %-16s A==B: %-5s A==golden: %-5s  %s'
              % (name, same, gok, ' '.join(others)))
    print('')
    if CONTROL:
        good = diff > 0
        print('CONTROL: %s   (%d/%d 个 ign 用例在新支上读出差异)'
              % ('PASS 新支活跃 + 位序=Lsb' if good else 'FAIL 新支没跑', diff, len(cases)))
        return 0 if good else 1
    print('RESULT: %s   (%d 个不一致 / 共 %d, 通过 %d)' % ('PASS' if bad == 0 else 'FAIL', bad, len(cases), ok))
    return 0 if bad == 0 else 1


sys.exit(main())
