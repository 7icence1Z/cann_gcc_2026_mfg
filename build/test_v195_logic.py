# -*- coding: utf-8 -*-
"""[v195] 本地单元测试：逐行模拟 kernel 里的 top-K 选择，与 numpy 参考对拍。

为什么必须做：本地 hostsim 的用例集全是 by==1，v195 的新路径（by>1 才走）
在本地是**死代码**，S4 只证明了"能编译"，没证明逻辑对。
在额度稀缺的夜里拿一炮去验未测代码是不能接受的。

kernel 逻辑（RadiusScanQueryNear）：
  1. 扫 [xb, xe)：d2 <= r2 且不被 ignSame 剔除的才入选
  2. 维护"无序 top-K + 跟踪最差元素"：
     - 未满 k：直接追加（并更新 worst）
     - 已满 k：d2 >= bd[worst] 丢弃；否则替换 worst 处，再 O(k) 重算 worst
  3. 选完后把选中的**索引**升序排序，写出

参考（假设 golden 的形状）：
  idx = np.nonzero(d2 <= r2)[0]
  if ign: idx = idx[idx != i]
  sel = idx[np.argsort(d2[idx], kind="stable")][:k]
  out  = np.sort(sel)
"""
import numpy as np


def kernel_near(xs, y, r2, k, ign, xb, xe, i, yb):
    """严格照 ops/radius/v195-nearestk/op_kernel/radius.cpp 的 RadiusScanQueryNear 写。"""
    bd = [0.0] * k
    bj = [0] * k
    got = 0
    worst = 0
    for j in range(xb, xe):
        diff = xs[j] - y
        d2 = float(np.dot(diff, diff))
        if not (d2 <= r2):
            continue
        if ign and (j - xb) == (i - yb):
            continue
        if got < k:
            bd[got] = d2
            bj[got] = j
            got += 1
            if got == 1 or d2 > bd[worst]:
                worst = got - 1
        else:
            if d2 >= bd[worst]:
                continue
            bd[worst] = d2
            bj[worst] = j
            wp = 0
            for t in range(1, k):
                if bd[t] > bd[wp]:
                    wp = t
            worst = wp
    sel = sorted(bj[:got])
    return sel


def ref_near(xs, y, r2, k, ign, xb, xe, i, yb):
    idx = np.arange(xb, xe)
    d2 = ((xs[xb:xe] - y) ** 2).sum(axis=1)
    keep = d2 <= r2
    idx, d2 = idx[keep], d2[keep]
    if ign:
        m = (idx - xb) != (i - yb)
        idx, d2 = idx[m], d2[m]
    order = np.argsort(d2, kind="stable")[:k]
    return sorted(int(v) for v in idx[order])


def old_scan(xs, y, r2, k, ign, xb, xe, i, yb):
    """对照：v115 的按扫描序取前 k（用例 1 走的就是这条）。"""
    out = []
    for j in range(xb, xe):
        diff = xs[j] - y
        d2 = float(np.dot(diff, diff))
        if d2 <= r2:
            if ign and (j - xb) == (i - yb):
                continue
            out.append(j)
            if len(out) == k:
                break
    return out


def run():
    rng = np.random.default_rng(20261117)
    bad = 0
    total = 0
    for trial in range(300):
        d = int(rng.integers(1, 4))
        n = int(rng.integers(1, 120))
        xs = rng.normal(size=(n, d)).astype(np.float64)
        y = rng.normal(size=d).astype(np.float64)
        k = int(rng.choice([1, 3, 8, 32, 64]))
        r2 = float(rng.choice([0.0, 0.05, 0.5, 2.0, 1e9]))
        ign = bool(rng.integers(0, 2))
        xb = int(rng.integers(0, max(1, n // 3 + 1)))
        xe = int(rng.integers(xb, n + 1))
        i = int(rng.integers(0, 50))
        yb = int(rng.integers(0, 50))
        a = kernel_near(xs, y, r2, k, ign, xb, xe, i, yb)
        b = ref_near(xs, y, r2, k, ign, xb, xe, i, yb)
        total += 1
        if a != b:
            bad += 1
            if bad <= 5:
                print("MISMATCH trial=%d d=%d n=%d k=%d r2=%g ign=%d [%d,%d) i=%d yb=%d"
                      % (trial, d, n, k, r2, ign, xb, xe, i, yb))
                print("   kernel:", a)
                print("   ref   :", b)
    print("\n对拍 %d 例，错 %d 例" % (total, bad))

    # 稠密情形：验证"两种选择准则确实给出不同答案"（这是 v195 能当探针的前提）
    rng = np.random.default_rng(7)
    xs = rng.normal(size=(200, 3))
    y = rng.normal(size=3)
    r2 = 1e9
    a = kernel_near(xs, y, r2, 32, False, 0, 200, 0, 0)
    o = old_scan(xs, y, r2, 32, False, 0, 200, 0, 0)
    inter = len(set(a) & set(o))
    print("稠密(200 候选/32 槽): top-K 与 扫描序前K 重合 %d/32 = %.3f" % (inter, inter / 32.0))
    print("  top-K  :", a[:8], "...")
    print("  扫描序 :", o[:8], "...")

    # 稀疏情形：两种准则必须给出同一答案（= 用例 1 为什么两天都没暴露）
    r2s = 0.35
    a = kernel_near(xs, y, r2s, 32, False, 0, 200, 0, 0)
    o = old_scan(xs, y, r2s, 32, False, 0, 200, 0, 0)
    print("稀疏(r2=0.35): top-K 与 扫描序前K 相同? %s  (命中 %d 个)" % (a == o, len(a)))

    return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(run())
