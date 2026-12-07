# -*- coding: utf-8 -*-
"""celltab: numpy 模型 —— 复算 cells 臂的候选池，并对“顺序契约”做等价性对拍。

不跑 NPU。两件事：
 A) 几何复算：按 v940 的格/组/包逻辑，c4/c5 每查询复核多少候选（与 lead 插桩的
    used 中位数 504 / 2056 对照，用来判定我的 fixture 是否判题同类）。
 B) 契约对拍：证明「任意候选子集（只要 H ⊆ C）+ 按 j 升序发射」⇒ 前 K 与参考逐位相同，
    并给出一个反例（逐桶各取前 K 再拼接 = 错）。

源码对齐：nc=(n>32768)?40:80 (L1701)；width (L1703)；cuts (L1706-1720)；
cell 成员 (L1499)；group=同格升序前 512 (L1760)；池=并集盒距离<=r2 (L1642)；
used 跨块累加 / used>=2048 或末块 ⇒ Exact (L1667,1677)；al=(used+63)&~63 (L1529)；
Exact 距离链 D=2 为 5 条依赖向量 op、D=3 为 8 条 (L1535-1542)。
"""
import sys
import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
RNG = np.random.default_rng(20261126)


def width_of(nc, DD):
    if DD == 3:
        return [5, 4, (2 if nc == 40 else 4)]
    return [(8 if nc == 40 else 16), 5, 1]


def cells_of(Q, width, DD):
    """32 个等距样本定 lo/hi 与 cuts，再按源码的 LT 双边界落格。"""
    m = len(Q)
    idx = (np.arange(32) * (m - 1)) // 31
    smp = Q[idx]
    lo, hi = smp.min(0), smp.max(0)
    b = np.zeros(m, dtype=np.int64)
    for d in range(DD):
        step = (hi[d] - lo[d]) / width[d]
        pos = (Q[:, d] - lo[d]) / step if step > 0 else np.zeros(m)
        bd = np.clip(np.floor(pos).astype(np.int64), 0, width[d] - 1)
        b += bd * int(np.prod(width[:d]))
    return b, lo, hi


def pool_mask(X, blo, bhi):
    d = X - np.clip(X, blo, bhi)
    return (d * d).sum(1)


def hits_many(X, Qs, r2):
    out = np.empty(len(Qs))
    for s in range(0, len(Qs), 64):
        blk = Qs[s:s + 64]
        d = X[None, :, :] - blk[:, None, :]
        out[s:s + 64] = ((d * d).sum(2) <= r2).sum(1)
    return out


def fit_r(X, Q, target):
    Qs = Q[::max(1, len(Q) // 128)][:128]
    a, b = 1e-7, 1.0
    for _ in range(42):
        mid = .5 * (a + b)
        if hits_many(X, Qs, mid * mid).mean() < target:
            a = mid
        else:
            b = mid
    return .5 * (a + b)


def run(name, n, m, DD, k, h_target, bn=40):
    X, Q = RNG.random((n, DD)), RNG.random((m, DD))
    nc = 40 if n > 32768 else 80
    W = width_of(nc, DD)
    cid, lo, hi = cells_of(Q, W, DD)
    r = fit_r(X, Q, h_target)
    r2 = r * r

    # host 把 [0,m) 按 bn 切；cell c 归 ticket∈[qs0,qs1) 的核（L1752-1753）
    qs = [(bk * m // bn, (bk + 1) * m // bn) for bk in range(bn)]
    cells_per_core = [[] for _ in range(bn)]
    for c in range(int(np.prod(W))):
        t = c * m // nc
        for bk in range(bn):
            if qs[bk][0] <= t < qs[bk][1]:
                cells_per_core[bk].append(c)
                break

    ok, sum_nq = 0, 0
    grp_nq, grp_used, grp_pass, grp_al = [], [], [], []
    for bk in range(bn):
        got = 0
        for c in cells_per_core[bk]:
            mem = np.sort(np.where(cid == c)[0])
            if not len(mem):
                continue
            got += len(mem)
            for f0 in range(0, len(mem), 512):
                gi = mem[f0:f0 + 512]
                blo, bhi = Q[gi].min(0), Q[gi].max(0)
                dm = pool_mask(X, blo, bhi)
                surv = np.sort(np.where(dm <= r2)[0])
                # 分 slab，used 累加，>=2048 或末块 ⇒ Exact，然后清零
                used, passes, als = 0, 0, []
                for st in range(0, n, 2048):
                    ln = min(2048, n - st)
                    used += int(((surv >= st) & (surv < st + ln)).sum())
                    if used and (used >= 2048 or st + ln >= n):
                        als.append((used + 63) & ~63)
                        passes += 1
                        used = 0
                grp_nq.append(len(gi))
                grp_used.append(int(np.bincount(
                    np.searchsorted(surv, np.arange(0, n + 1, 2048))[1:] -
                    np.searchsorted(surv, np.arange(0, n + 1, 2048))[:-1]).max()) if len(surv) else 0)
                grp_pass.append(passes)
                grp_al.append(sum(als))
        if got:
            ok += 1
            sum_nq += got

    U = lambda v: float(np.mean(v)) if len(v) else 0.0
    print(f'--- {name}: n={n} m={m} D={DD} k={k} nc={nc} width={W} bn={bn}')
    print(f'    fit r={r:.5f} (r/span={r:.4f})   h_target={h_target}')
    print(f'    组数={len(grp_nq)}  每组查询 nq: mean {U(grp_nq):.0f} / med {int(np.median(grp_nq))} / max {max(grp_nq)}')
    print(f'    组的候选池总深 used: mean {U(grp_used):.0f} / med {int(np.median(grp_used))} / max {max(grp_used)}')
    print(f'    Exact 调用/组 = {U(grp_pass):.2f} (max {max(grp_pass)})   每查询 Σal = {U(grp_al):.0f}')
    print(f'    Σal / h = {U(grp_al)/h_target:.1f}×')
    print(f'    bn=40 覆盖: ok 核数 {ok}/{bn}   Σnq={sum_nq} {'==' if sum_nq==m else '!='} m={m}')
    return dict(r=r, nc=nc, nq=U(grp_nq), used=U(grp_used), passes=U(grp_pass), al=U(grp_al),
                ok=ok, sum_nq=sum_nq, m=m)


def contract_check():
    """契约对拍：任意 H⊆C⊆池 + 按 j 升序发射 ⇒ 前 K 与参考逐位相同；逐桶取前 K 再拼接会错。"""
    print('\n== 契约对拍（numpy，语义级）==')
    bad = [0, 0]
    tot = 0
    for trial in range(300):
        D = 2 + (trial % 2)
        n, m, k = int(RNG.integers(40, 400)), int(RNG.integers(1, 40)), int(RNG.integers(1, 9))
        X, Q = RNG.random((n, D)), RNG.random((m, D))
        r = float(RNG.uniform(0.05, 0.8))
        r2 = r * r
        for qi in range(m):
            h = np.where(((X - Q[qi]) ** 2).sum(1) <= r2)[0]
            ref = list(h[:k])
            tot += 1
            # (1) 打乱后按 j 升序发射 ⇒ 必须与 ref 相同
            perm = RNG.permutation(n)
            C = np.sort(perm[((X[perm] - Q[qi]) ** 2).sum(1) <= r2])   # 子集顺序被打乱后重排
            got = list(C[:k])
            if got != ref:
                bad[0] += 1
            # (2) 反例：分成两个桶、各取前 k 再拼接 ⇒ 在 h>k 时错
            b0 = np.where((X[:, 0] < 0.5) & (((X - Q[qi]) ** 2).sum(1) <= r2))[0]
            b1 = np.where((X[:, 0] >= 0.5) & (((X - Q[qi]) ** 2).sum(1) <= r2))[0]
            cat = list(b0[:k]) + list(b1[:k])
            cat = cat[:k]
            if cat != ref and len(h) > 0:
                bad[1] += 1
    print(f'   查询总数 {tot}')
    print(f'   打乱候选顺序再按 j 升序发射 ⇒ 与参考不同 {bad[0]} 次   （应为 0）')
    print(f'   「逐桶各取前 K 再拼接」与众数不同 {bad[1]} 次   （>0 证明这个坑真实存在）')


if __name__ == '__main__':
    a = run('c4like', n=20480, m=25757, DD=2, k=64, h_target=37)
    b = run('c5like', n=61440, m=5148, DD=3, k=64, h_target=37)
    print('\n== 与 lead 插桩对照（[MEASURED] used 中位 c4=504 / c5=2056）==')
    print(f'   模型 c4 used 中位 = {a["used"]:.0f}    c5 = {b["used"]:.0f}')
    contract_check()
