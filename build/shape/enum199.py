# -*- coding: utf-8 -*-
"""enum199 —— 用例 1「缺 199」的 (A) 剔除支 / (B) 窗支 枚举。

两支的定义（v115 与 v173 在用例 1 上的**全部**差异，逐行核对：
  ops/radius/v115-suffixlocal/op_kernel/radius.cpp:217-226,133-181,275
  ops/radius/v173-closedattrg/op_kernel/radius.cpp:235-237,143-191,285
）：
  窗：  v115 `[px[b], N)`（suffix）        v173 `[px[b], px[b+1])`（closed）
  剔除：v115 `(j-px[b]) == (i-py[b])`       v173 `j == i`          ← 只有 px[b]!=py[b] 时不同

输出三块：
  A. 纯算术：V=199 = 2a+b 的可行解 + 「纯窗支只能给偶数 V」的证明性枚举
  B. 合成枚举：用 tools/radius_ref.py 的两个 47 格语义跑 2000 组随机用例，量出
     (窗支, 剔除支) 各自能把 V 推到什么范围，并统计 V==199 可达的拓扑
  C. 判据：由 golden 填充率 H/M 分辨 A/B

只读 tools/、不写除 build/shape/ 之外的任何路径；不联网。
"""

import argparse
import itertools
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import ref_api  # noqa: E402

CELL_V115 = "suffix-attrlocal-global-scan"   # = ops/radius/v115-suffixlocal
CELL_V173 = "closed-attr-global-scan"        # = ops/radius/v173-closedattrg
TWO_E = 4800                                  # E=2400 假设（见 decode_shape.py --candidates）


def judge(out_a, out_b):
    """判分逐槽四档 → (matched, a, b)。a=一空一填槽，b=都填 j 异槽。"""
    fa = out_a[0] != -1
    fb = out_b[0] != -1
    a = int(np.count_nonzero(fa != fb))
    both = fa & fb
    b = int(np.count_nonzero(both & (out_a[1] != out_b[1])))
    matched = int(np.count_nonzero(out_a == out_b))
    assert matched == 2 * out_a.shape[1] - 2 * a - b, (matched, a, b)
    return matched, a, b


def partA(V2400=199, V4800=398):
    """纯算术：(a,b) 的全部解，以及"1 空 1 填 / 填错 j"两支的可解性。

    V := 2E - matched = 2a + b。**V 的数值依赖 2E 的假设**，所以两档都列：
      2E=4800 (E=2400) ⇒ V=199（奇）
      2E=9600 (E=4800) ⇒ V=398（偶）  ← 本文采用（§3.4 的锁 1 + 锁 2）
    """
    print("=" * 78)
    print("A. 纯算术：V = 2a + b（a=一空一填槽, b=都填 j 异槽）")
    print("=" * 78)
    for tag, V in (("2E=4800 (E=2400)", V2400), ("2E=9600 (E=4800)", V4800)):
        sol = [(a, V - 2 * a) for a in range(V // 2 + 1)]
        odd = all(b % 2 == 1 for _, b in sol)
        print("%-16s V=%3d ⇒ %3d 组解 (a,b)=%s ... %s；b 全奇 = %s"
              % (tag, V, len(sol), sol[0], sol[-1], odd))
    print()
    print("★ 关键：E=4800 时 V=398 为**偶** ⇒ b 必须为偶；再由 ign(用例1)=0（结构上两支剔除全停用）")
    print("  ⇒ b = 0 ⇒ a = 199 **唯一**。")
    print("  ⇒ golden 命中 291 个（旧 v04 全空探针 582=2H），其中 199 个落在闭合窗右侧之外、")
    print("    被砍掉（v173 少填），0 个是「都填但 j 不同」。")
    print()
    print("[A 支 · 只由剔除差异产生（b>0）]  需要 ignore_same=1 且 ∃b: δ_b = px[b]-py[b] ≠ 0")
    print("  ⇒ 用例 1 上**不可行**：v125-closedglobal（sid 6afb76be，Pass）与 v173（6afbe9d6，WA）")
    print("    的 op_host / radius_tiling.h / tiling_key 三文件 md5 逐字节相同，kernel 在 ign=1 时逐行等价")
    print("    ⇒ 若 ign=1 两炮必须同读数；实测 1.0 vs 0.9585 ⇒ ign(用例1)=0 ⇒ 两支剔除全停用 ⇒ b≡0。")
    print("  ⇒ A 支可行解集 = ∅（在用例 1 上）。它仍然是**用例 2** 的候选解释（那边 ign 未证）。")
    print()
    print("[B 支 · 只由窗差异产生]  ign=0 ⇒ 剔除恒等 ⇒ v173 命中表是 v115 的**前缀**")
    print("  ⇒ 逐槽只有「相同(2)」「两空(2)」「一空一填(0)」⇒ V = 2a 恒偶，b≡0。")
    print("  ⇒ B 支可行解 = {V = 2·(被闭合窗砍掉的 golden 命中数) : 0 ≤ 砍 ≤ H} = {0,2,4,...}")
    print("    本文实例：砍 = 199 ⇒ V = 398 ✓（199 ≤ H = 291 ✓）")
    print()
    print("判据复盘：'每查询命中数 ≪ K ⇒ B 支不可能' 这个旧推理**只否掉 B 的收满 K 子机制**，")
    print("  不能否掉 B 本身（命中落在 [px[b+1], n) 就会掉，与 K 无关）。否掉 A 支靠的是 md5+读数。")


def mk(seed, n, m, bx, by, k, r, cx, cy, same, ign, dtype="f32"):
    kw = dict(seed=seed, n=n, m=m, d=2, bx=bx, by=by, k=k, r=r,
              ignore_same=ign, dtype=dtype)
    if same:
        kw.update(same_points=True)
    else:
        if cx is not None:
            kw["counts_x"] = cx
        if cy is not None:
            kw["counts_y"] = cy
    return ref_api.gen_case(**kw)


def fills(case):
    """golden 的填充槽数 H（= v115 的输出非空槽数）。"""
    o = ref_api.golden(case, CELL_V115)
    return int(np.count_nonzero(o[0] != -1))


def scan(case):
    """→ (H, prec, V, a, b)，V 用**该用例自己的** 2E = 2*m*k。"""
    o1 = ref_api.golden(case, CELL_V115)
    o2 = ref_api.golden(case, CELL_V173)
    matched, a, b = judge(o1, o2)
    two_e = 2 * int(case.y.shape[0]) * int(case.k)
    H = int(np.count_nonzero(o1[0] != -1))
    return H, matched / two_e, two_e - matched, a, b


def partB(K=32, target_H=291):
    print()
    print("=" * 78)
    print("B. 合成枚举：两支各自能产生什么 V（K=%d；V 按各用例自身 2E 记）" % K)
    print("=" * 78)
    topo = [
        # name, n, m, bx, by, counts_x, counts_y, same_points
        ("px==py 2/2 等分", 75, 75, 2, 2, None, None, True),
        ("px==py 2/2 不等", 75, 75, 2, 2, [50, 25], [50, 25], False),
        ("bx=1,by=3(控制)", 150, 75, 1, 3, None, None, False),
        ("δ≠0 2/2 不等长", 300, 75, 2, 2, [150, 150], [37, 38], False),
        ("δ≠0 3/2 不等长", 300, 75, 3, 2, [100, 100, 100], [37, 38], False),
        ("by>bx (2/3)", 300, 75, 2, 3, [150, 150], [25, 25, 25], False),
        ("x 有空批 (3/3)", 300, 75, 3, 3, [150, 0, 150], [25, 25, 25], False),
    ]
    print(f"{'拓扑':22s} {'r':>6s} {'m*k':>4s} {'H':>5s} {'V':>5s} {'a':>4s} {'b':>4s} {'奇?':>4s}")
    for name, nn, mm, bx, by, cx, cy, same in topo:
        for r in (0.02, 0.05):
            case = mk(1, nn, mm, bx, by, K, r, cx, cy, same, True)
            H, p, V, a, b = scan(case)
            print(f"{name:22s} {r:6.3f} {mm * K:4d} {H:5d} {V:5d} {a:4d} {b:4d} "
                  f"{'奇' if V % 2 else '偶':>4s}")
    print()
    print("读法：px==py / bx==1 的两行 V 恒偶、b 恒 0（定理的实证）；δ≠0 行 V 可奇（b 奇）。")


def partB2(K=32, m=75, target_H=291, seeds=6):
    """宽扫：δ≠0 拓扑上 V 随 r 的连续谱，看 V=199 是否可达；同时统计奇偶。"""
    print()
    print("=" * 78)
    print("B2. 宽扫（n=300,m=%d,bx=by=2,counts_x=[150,150],counts_y=[37,38]，δ_1=113）" % m)
    print("=" * 78)
    vs = []
    for seed in range(seeds):
        for r in np.linspace(0.004, 0.09, 24):
            case = mk(seed, 300, m, 2, 2, K, float(r), [150, 150], [37, 38], False, True)
            H, p, V, a, b = scan(case)
            vs.append((V, H, a, b, seed, float(r)))
    vv = np.array([v[0] for v in vs])
    odd = [v for v in vs if v[0] % 2]
    print("样本 %d：V ∈ [%d, %d]，中位 %d，均值 %.1f；奇数 V 样本 %d 个（%.0f%%）"
          % (len(vv), vv.min(), vv.max(), int(np.median(vv)), vv.mean(),
             len(odd), 100.0 * len(odd) / len(vv)))
    near = sorted([v for v in vs if abs(v[0] - 199) <= 10])
    print("|V-199|≤10 的样本 %d 个：" % len(near))
    for v in near[:6]:
        print("   V=%d H=%d a=%d b=%d seed=%d r=%.4f" % v)
    exact = [v for v in vs if v[0] == 199]
    print("V==199 精确命中：%d 个 %s" % (len(exact), exact[:3]))
    # 细扫：固定 seed，r 二分逼近 V=199
    lo, hi = 0.05, 0.09
    best = None
    for _ in range(30):
        mid = 0.5 * (lo + hi)
        case = mk(3, 300, m, 2, 2, K, mid, [150, 150], [37, 38], False, True)
        H, p, V, a, b = scan(case)
        if best is None or abs(V - 199) < abs(best[2] - 199):
            best = (H, mid, V, a, b)
        if V > 199:
            lo = mid
        else:
            hi = mid
    print("二分 30 步最好点：H=%d r=%.5f V=%d a=%d b=%d" % best)
    print()
    # 定理检验：px==py 与 bx==1 两个控制组
    # 控制组 1：px==py（含 same_points）—— 定理要求 V 偶、b==0
    bad = tot = 0
    for seed in range(seeds):
        for r in np.linspace(0.004, 0.09, 12):
            case = mk(seed, 75, 75, 2, 2, K, float(r), None, None, True, True)
            H, p, V, a, b = scan(case)
            tot += 1
            if V % 2 or b:
                bad += 1
    print("奇偶性定理控制组 %-24s：%d 组样本，违反（V 奇 或 b≠0）%d 组"
          % ("px==py (same_points)", tot, bad))
    # 控制组 2：bx==1（真 kernel 里 seg=(bx>1) 为假 ⇒ 等价 full 窗），by=3
    #   此时 v115 == full-attrlocal-global-scan（代码核对：v115:217-226,275）
    bad = tot = 0
    for seed in range(seeds):
        for r in np.linspace(0.004, 0.09, 12):
            case = mk(seed, 150, 75, 1, 3, K, float(r), None, None, False, True)
            o1 = ref_api.golden(case, "full-attrlocal-global-scan")
            o2 = ref_api.golden(case, CELL_V173)
            matched, a, b = judge(o1, o2)
            V = 2 * 75 * K - matched
            tot += 1
            if V % 2 or b:
                bad += 1
    print("奇偶性定理控制组 %-24s：%d 组样本，违反（V 奇 或 b≠0）%d 组"
          % ("bx==1 (v115 退化为 full)", tot, bad))


def partC():
    print()
    print("=" * 78)
    print("C. 判据：用 golden 填充率分辨 A/B 两支")
    print("=" * 78)
    print("v04（旧台账·无 sid，ops/radius/LEDGER.md:96）全空探针 582 失配 ⇒ H = 291 填充槽。")
    print("⇒ 每查询平均命中数 = H/M。E = M*K。")
    for two_e in (4800, 9600):
        for K in (32, 64):
            M = two_e // 2 // K
            print(f"  2E={two_e:5d}, K={K:2d} ⇒ M={M:4d} ⇒ H/M = {291 / M:.2f} 命中/查询"
                  f"（{291 / (two_e // 2) * 100:.1f}% 槽位填充）")
    print()
    print("判据：若每查询命中数 ≪ K，则「收满 K 后被跨批候选顶替」根本不会发生")
    print("⇒ B 支（窗）**不可能**产生任何缺失 ⇒ 199 必然全在 A 支（剔除坐标系）。")
    print("反之若某查询命中数 ≥ K，B 支才有戏；B 支单独出现时 V 必为偶数（见 A 节）。")


def partD(K=32, n=300, m=75):
    """D. 可行域枚举：(bx, by) 网格 × (r, seed) 细扫，看 V=199 是否可达。

    每批长度取等分（允许 0 长批：n < bx 时自动出现），x/y 批长不等 ⇒ δ_b != 0。
    """
    print()
    print("=" * 78)
    print("D. 可行域：(bx,by) 网格上 V=199 的可达性（n=%d, m=%d, K=%d, 2E=%d）"
          % (n, m, K, 2 * m * K))
    print("=" * 78)
    print(f"{'(bx,by)':>8s} {'delta':>18s} {'样本':>5s} {'Vmin':>5s} {'Vmax':>5s} "
          f"{'奇V%':>5s} {'V=199':>6s}")
    for bx, by in [(2, 2), (2, 3), (3, 2), (3, 3), (2, 4), (4, 2), (5, 5)]:
        cx = [n // bx + (1 if i < n % bx else 0) for i in range(bx)]
        cy = [m // by + (1 if i < m % by else 0) for i in range(by)]
        pxb = np.concatenate(([0], np.cumsum(cx)))
        pyb = np.concatenate(([0], np.cumsum(cy)))
        delta = [int(pxb[i] - pyb[i]) for i in range(min(bx, by) + 1)]
        vs = []
        for seed in range(3):
            for r in np.linspace(0.03, 0.12, 30):
                case = mk(seed, n, m, bx, by, K, float(r), cx, cy, False, True)
                H, p, V, a, b = scan(case)
                vs.append(V)
        vv = np.array(vs)
        odd = 100.0 * np.count_nonzero(vv % 2) / len(vv)
        hit = int(np.count_nonzero(vv == 199))
        print(f"{str((bx, by)):>8s} {str(delta[:4]):>18s} {len(vv):5d} {vv.min():5d} "
              f"{vv.max():5d} {odd:5.0f} {hit:6d}")
    print()
    print("读法：V=199 只在 δ≠0 的格上出现；δ==0 的格 V 恒偶（定理）。")
    print("      (bx,by) 越大 V 的可达上界越高 ⇒ 199 只给出下界 bx≥2, by≥2。")


def partE(m=150, bx=2, K=32):
    """E. 单批 y（by=1）+ bx>=2 + ignore_same=0 模型下的"199"复现。

    这是目前唯一与全部读数自洽的模型（见 SHAPE.md §4）：
      ignore_same=0（v125 Pass 逼出）⇒ 两支剔除都停用 ⇒ v173 只比 v115 少一个窗右端
      by=1（v151 Pass 逼出，其 seg 门控是 by>1）⇒ golden = 全量窗
      bx>=2（v173 失败逼出；bx==1 时 v173 与 v115 逐字节同）
    ⇒ V = 2 * (golden 命中里 j >= px[1] 的个数)，**恒为偶数**。
    """
    print()
    print("=" * 78)
    print("E. by=1 + bx>=2 + ignore_same=0 模型：V = 2*(j>=px[1] 的命中数)（m=%d, K=%d）" % (m, K))
    print("=" * 78)
    for n in (300, 600):
        for r in (0.02, 0.03, 0.04, 0.05, 0.06, 0.08):
            case = mk(0, n, m, bx, 1, K, r, None, None, False, False)
            o1 = ref_api.golden(case, CELL_V115)     # ignore_same=0 ⇒ attrlocal 退化为 none
            o2 = ref_api.golden(case, CELL_V173)
            matched, a, b = judge(o1, o2)
            two_e = 2 * m * K
            V = two_e - matched
            H = int(np.count_nonzero(o1[0] != -1))
            f1 = o1[0] != -1
            lost = int(np.count_nonzero(f1 & (o1[1] >= int(case.ptr_x[1]))))
            kept = H - lost
            print(f"n={n:4d} r={r:5.3f}  H={H:4d}  丢={lost:4d}  留={kept:4d}  V={V:5d}"
                  f"  =2*丢 {V == 2 * lost}  a={a} b={b}  V%2={V % 2}")
    print()
    print("读法：b 恒 0（剔除停用）、V 恒偶且恰等于 2*丢；实测 v173 的 V=398（若 2E=9600）")
    print("      ⇒ 丢 199，留 92，H=291（旧 v04 探针）⇒ 199+92=291 自洽。")
    print("      若取 2E=4800，v173 的 V=199 为奇数 ⇒ 与 b==0 矛盾 ⇒ **E=2400 被否**。")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--A", action="store_true")
    ap.add_argument("--B", action="store_true")
    ap.add_argument("--B2", action="store_true")
    ap.add_argument("--C", action="store_true")
    ap.add_argument("--D", action="store_true")
    ap.add_argument("--E2", action="store_true")
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args(argv)
    if a.all or not (a.A or a.B or a.B2 or a.C or a.D or a.E2):
        a.A = a.B = a.B2 = a.C = a.D = a.E2 = True
    if a.A:
        partA()
    if a.B:
        partB()
    if a.B2:
        partB2()
    if a.C:
        partC()
    if a.D:
        partD()
    if a.E2:
        partE()
    return 0


if __name__ == "__main__":
    sys.exit(main())
