# -*- coding: utf-8 -*-
"""v572 差异根因探针：把「真命中集」用 float32 逐维累加算出来，
再拿两臂的 OUTBIN 去比对，检验几个假设（阈值边缘 / 查询错位 / 结构偏差）。

用法： python -X utf8 -B build\\v572_verify\\probe.py F1
"""
import sys, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))


def load_meta(fx):
    f = open(os.path.join(HERE, "fx", fx, "meta.txt")).read().split()
    return dict(m=int(f[0]), K=int(f[1]), n=int(f[2]), D=int(f[3]), bx=int(f[4]),
                by=int(f[5]), r=float(f[6]), dt=f[7],
                ign=int(f[8]) if len(f) > 8 else 0)


def d2_all(x, y, q):
    """与 kernel / oracle 同结合序：sum_d ((x_d - y_d)^2)，float32 依次累加。"""
    D = x.shape[1]
    acc = None
    for d in range(D):
        t = np.float32(x[:, d] - y[q, d])
        t = np.float32(t * t)
        acc = t if acc is None else np.float32(acc + t)
    return acc


def main():
    fx = sys.argv[1]
    md = load_meta(fx)
    m, K, n, D = md["m"], md["K"], md["n"], md["D"]
    dt = "<f4" if md["dt"] == "fp32" else "<f2"
    x = np.fromfile(os.path.join(HERE, "fx", fx, "x.bin"), dtype=dt).reshape(n, D).astype(np.float32)
    y = np.fromfile(os.path.join(HERE, "fx", fx, "y.bin"), dtype=dt).reshape(m, D).astype(np.float32)
    r2 = np.float32(md["r"]) * np.float32(md["r"])
    ref = np.fromfile(os.path.join(HERE, "fx", fx, "ref.bin"), dtype="<i8")
    R0 = ref[:m * K].reshape(m, K)
    R1 = ref[m * K:2 * m * K].reshape(m, K)
    # 真命中集（float32 同序累加）
    T = []
    marg = []
    for q in range(m):
        d2 = d2_all(x, y, q)
        if md["ign"]:
            d2[q] = np.float32(1e30)
        hit = np.nonzero(d2 <= r2)[0]
        T.append(hit.tolist())
        for j in hit:
            marg.append(("in", float(r2 - d2[j])))
        bad = np.nonzero(d2 > r2)[0]
        if bad.size:
            k = bad[np.argmin(d2[bad])]
            marg.append(("out", float(d2[k] - r2)))
    for arm in ("p550", "p572f"):
        p = os.path.join(HERE, "out", "%s_%s.bin" % (arm, fx))
        if not os.path.exists(p):
            continue
        got = np.fromfile(p, dtype="<i8")
        G0 = got[:m * K].reshape(m, K)
        G1 = got[m * K:2 * m * K].reshape(m, K)
        # 臂的实际命中列表 = row1 中 >=0 的部分
        bad = 0
        mism_kind = {"missing": 0, "extra": 0, "same_count_diff": 0}
        for q in range(m):
            g = [int(v) for v in G1[q] if v >= 0]
            t = T[q][:K]
            if g != t:
                bad += 1
                sg, st = set(g), set(t)
                if sg - st and not (st - sg):
                    mism_kind["extra"] += 1
                elif st - sg and not (sg - st):
                    mism_kind["missing"] += 1
                else:
                    mism_kind["same_count_diff"] += 1
        print("[%s] 与 float32 真值不同的查询数 = %d/%d  %s" % (arm, bad, m, mism_kind))
    print("阈值边缘量级：min(|d2-r2|) 榜单前 5 = %s" % sorted([abs(v) for _, v in marg])[:5])
    # 抽查 F1 的那几个点
    for (q, j) in [(1, 216), (6, 714), (7, 711), (13, 495)]:
        if q < m and j < n:
            d2 = d2_all(x, y, q)
            print("  d2(y[%d], x[%d]) = %.9g  r2 = %.9g  delta = %+.3e  hit=%s"
                  % (q, j, d2[j], r2, d2[j] - r2, bool(d2[j] <= r2)))
    # 真命中数 vs 参考命中数
    cntT = [len(t[:K]) for t in T]
    cntR = [(R1[q] >= 0).sum() for q in range(m)]
    print("真命中/查询 sum=%d ；ref 命中 sum=%d ；一致=%s" % (sum(cntT), sum(cntR), cntT == cntR))


if __name__ == "__main__":
    main()
