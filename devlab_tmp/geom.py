import numpy as np, os
D = r"D:\cann_gcc_2026_mfg\devlab_tmp\fx\c4"
X = np.fromfile(os.path.join(D, "x.bin"), dtype=np.float32).reshape(-1, 2)
Y = np.fromfile(os.path.join(D, "y.bin"), dtype=np.float32).reshape(-1, 2)
r = 0.126; r2 = r * r
print("X range x[%.3f,%.3f] y[%.3f,%.3f]" % (X[:,0].min(), X[:,0].max(), X[:,1].min(), X[:,1].max()))
print("Y range x[%.3f,%.3f] y[%.3f,%.3f]" % (Y[:,0].min(), Y[:,0].max(), Y[:,1].min(), Y[:,1].max()))
REP = {
 0: [12, 565, 869, 2445, 2708, 5355, 6350, 6613, 6677, 7156, 10884, 12800, 15655, 17649, 17945, 20420],
 1: [68, 450, 574, 663, 0, 2521, 3433, 5131, 8, 10529, 12452, 12587, 14406, 15088, 17294, 5, 18768],
}
for qi in sorted(REP):
    q = Y[qi]
    print("=== row %d query=(%.4f,%.4f)" % (qi, q[0], q[1]))
    print("  TRUE hits:")
    for p in np.nonzero(((X - q) ** 2).sum(axis=1) <= r2)[0]:
        dx, dy = X[p] - q
        print("    p=%5d xy=(%8.4f,%8.4f) d=(%8.4f,%8.4f) d2=%.6f" % (p, X[p,0], X[p,1], dx, dy, dx*dx+dy*dy))
    print("  REPORTED:")
    for p in REP[qi]:
        if p >= X.shape[0]: continue
        dx, dy = X[p] - q
        print("    p=%5d xy=(%8.4f,%8.4f) d=(%8.4f,%8.4f) d2=%.6f |dx|=%.4f |dy|=%.4f" % (p, X[p,0], X[p,1], dx, dy, dx*dx+dy*dy, abs(dx), abs(dy)))
