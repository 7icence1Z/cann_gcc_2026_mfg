import numpy as np, sys

def load(d):
    return (np.fromfile(d + '/x.bin', dtype=np.float16).astype(np.float32),
            np.fromfile(d + '/y.bin', dtype=np.float16).astype(np.float32),
            float(open(d + '/r.txt').read()))

def main():
    tag, d, m, K, n, D = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]), int(sys.argv[6])
    x, y, r = load(d)
    x = x.reshape(n, D); y = y.reshape(m, D)
    r = np.float32(r); r2 = np.float32(r * r)
    blocks = [64, 128, 256, 512]
    acc = {b: [0, 0, 0] for b in blocks}   # [blocks, empty_x, empty_xy]
    tot = [0, 0, 0]
    for i in range(m):
        d0 = (x - y[i]).astype(np.float32)
        mx = (np.abs(d0[:, 0]) <= r)
        s2 = (d0[:, 0] * d0[:, 0]).astype(np.float32)
        s2 = (s2 + (d0[:, 1] * d0[:, 1]).astype(np.float32)).astype(np.float32)
        mxy = (s2 <= r2)
        a = s2.copy()
        for j in range(2, D):
            a = (a + (d0[:, j] * d0[:, j]).astype(np.float32)).astype(np.float32)
        mh = (a <= r2)
        tot[1] += int(mx.sum()); tot[2] += int(mxy.sum()); tot[0] += n
        for b in blocks:
            nb = (n + b - 1) // b
            bx = mx.reshape(nb, b).any(axis=1)
            bxy = mxy.reshape(nb, b).any(axis=1)
            acc[b][0] += nb
            acc[b][1] += int((~bx).sum())
            acc[b][2] += int((~bxy).sum())
    print("== %s m=%d n=%d D=%d r=%.4f" % (tag, m, n, D, r))
    print("   lane survive: 1axis=%.3f  2axis=%.3f  hit=%.4f" % (tot[1] / tot[0], tot[2] / tot[0], tot[2] / tot[0] if D == 2 else np.nan))
    for b in blocks:
        nb, ex, exy = acc[b]
        print("   block=%-3d  #blocks/query=%.0f  empty(1axis)=%.5f  empty(2axis)=%.5f" % (b, nb / m, ex / nb, exy / nb))

main()
