import numpy as np

NBITS = 256; GRID = 1.0/256.0
NB = 2048

def make_xy(rng, n, m, d):
    ip = rng.integers(0, NBITS, size=(n, d), dtype=np.int64)
    iq = rng.integers(0, NBITS, size=(m, d), dtype=np.int64)
    x = ((ip + 0.5) * GRID).astype(np.float64)
    y = ((iq + 0.5) * GRID).astype(np.float64)
    return x, y

def zero_fraction(xk, yk, r, k, nb=NB, chunk=16):
    """Replicate RadiusGridScan's per-(query,chunk) visit order and count
    visited pairs whose CompareScalar mask is all-zero (selv == 0)."""
    n = xk.shape[0]; m = yk.shape[0]; d = xk.shape[1]
    r32 = np.float32(r); r2 = float(np.float32(r32*r32))
    nch = (n + nb - 1)//nb
    visited = zero = 0
    hits_per_pair = []
    per_q = np.zeros(m, dtype=np.int64)
    for i0 in range(0, m, chunk):
        i1 = min(m, i0+chunk)
        dx = xk[None, :, :] - yk[i0:i1, None, :]
        d2 = np.zeros((i1-i0, n), dtype=np.float64)
        for c in range(d):
            d2 += dx[:, :, c]*dx[:, :, c]
        dec = d2 <= r2
        for q in range(i1-i0):
            cnt = 0
            row = dec[q]
            for ci in range(nch):
                if cnt >= k:
                    break
                lo = ci*nb; hi = min(n, lo+nb)
                h = int(row[lo:hi].sum())
                visited += 1
                hits_per_pair.append(h)
                if h == 0:
                    zero += 1
                cnt += min(h, k-cnt)
            per_q[i0+q] = cnt
    hp = np.asarray(hits_per_pair)
    return dict(p=zero/visited, visited=visited, zero=zero, nch=nch,
                mean_hits=float(hp.mean()), pairs_all=visited,
                p_all_pairs=zero/(m*nch),
                q_full=int((per_q >= k).sum()))

SH = [("c4", 131071, 190, 64, 2, np.float32),
      ("c5", 131071, 190, 64, 3, np.float16)]
RAD = [("r0002", 0.002), ("r0020", 0.02)]
pairs = {}
for name, n, m, k, d, dt in SH:
    rng = np.random.default_rng(4140+d)
    x, y = make_xy(rng, n, m, d)
    xk = x.astype(dt).astype(np.float64); yk = y.astype(dt).astype(np.float64)
    for tag, r in RAD:
        s = zero_fraction(xk, yk, r, k)
        pairs[(name, tag)] = s
        print("%-3s %-6s p=%.4f  visited=%6d zero=%6d  nch=%d  mean_hits/pair=%.3f  "
              "p_over_all_64chunks=%.4f  q_full=%d" % (
              name, tag, s["p"], s["visited"], s["zero"], s["nch"],
              s["mean_hits"], s["p_all_pairs"], s["q_full"]))
