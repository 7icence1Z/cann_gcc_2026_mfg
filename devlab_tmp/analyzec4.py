import numpy as np, sys, os
D = r"D:\cann_gcc_2026_mfg\devlab_tmp\fx\c4"
X = np.fromfile(os.path.join(D, "x.bin"), dtype=np.float32).reshape(-1, 2)
Y = np.fromfile(os.path.join(D, "y.bin"), dtype=np.float32).reshape(-1, 2)
r = 0.126
r2 = r * r
n = X.shape[0]; m = Y.shape[0]
print("n=%d m=%d r=%g" % (n, m, r))

REP = {
 0: [12, 565, 869, 2445, 2708, 5355, 6350, 6613, 6677, 7156, 10884, 12800, 15655, 17649, 17945, 20420],
 1: [68, 450, 574, 663, 0, 2521, 3433, 5131, 8, 10529, 12452, 12587, 14406, 15088, 17294, 5, 18768],
 2: [82, 559, 620, 780, 815, 955, 973, 1575, 21, 2880, 3162, 3613, 4169, 4387, 5146, 5550, 6145, 6228, 7082, 7090],
}

# true hit counts
def hits(j):
    d = X[:, 0] - Y[j, 0]; e = X[:, 1] - Y[j, 1]
    return np.nonzero(d * d + e * e <= r2)[0]

cnts = np.array([len(hits(j)) for j in range(min(m, 512))])
print("true hits over first 512 queries: mean=%.2f min=%d max=%d" % (cnts.mean(), cnts.min(), cnts.max()))

for qi, lst in REP.items():
    lst = [p for p in lst if p < n]
    print("--- row %d: %d reported pids" % (qi, len(lst)))
    # 1) exact-set search over queries
    best = []
    for j in range(m):
        h = hits(j)
        inter = len(set(h.tolist()) & set(lst))
        best.append((inter, j, len(h)))
    best.sort(reverse=True)
    print("  top query matches (inter,j,njhits):", best[:5])
    # 2) does the reported set match exactly the hits of some query?
    for inter, j, nh in best[:3]:
        print("    j=%d inter=%d/%d truecount=%d" % (j, inter, len(lst), nh))
    # 3) centroid / phantom-location test
    P = X[np.array(lst)]
    c = P.mean(axis=0)
    dd = np.sqrt(((Y - c) ** 2).sum(axis=1))
    jc = int(dd.argmin())
    print("  centroid=(%.4f,%.4f) nearest query j=%d dist=%.4f" % (c[0], c[1], jc, dd[jc]))
    # 4) implied radius: sorted distances from the TRUE query
    d2 = ((X[np.array(lst)] - Y[qi]) ** 2).sum(axis=1)
    print("  dist2 from true query: min=%.5f med=%.5f max=%.5f (r2=%.5f)" % (d2.min(), np.median(d2), d2.max(), r2))
    # 5) how many are within r of the nearest query?
    print("  within r of nearest query j=%d: %d" % (jc, len(hits(jc))))
