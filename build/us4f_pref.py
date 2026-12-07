import sys, numpy as np

def load(d):
    x = np.fromfile(d + '/x.bin', dtype=np.float16).astype(np.float32)
    y = np.fromfile(d + '/y.bin', dtype=np.float16).astype(np.float32)
    r = float(open(d + '/r.txt').read())
    return x, y, r

def stats(v, n, name):
    v = np.array(v, dtype=np.float64)
    f = v / n
    print("%-6s abs: min=%d  p25=%d  med=%d  p75=%d  max=%d  mean=%.1f" %
          (name, v.min(), np.percentile(v, 25), np.median(v), np.percentile(v, 75), v.max(), v.mean()))
    print("%-6s frac: min=%.4f p25=%.4f med=%.4f p75=%.4f max=%.4f mean=%.4f" %
          (name, f.min(), np.percentile(f, 25), np.median(f), np.percentile(f, 75), f.max(), f.mean()))
    return f

def ceil64(k):
    return (int(k) + 63) // 64 * 64

def main():
    tag, d, m, K, n, D = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]), int(sys.argv[6])
    x, y, r = load(d)
    x = x.reshape(n, D); y = y.reshape(m, D)
    r = np.float32(r); r2 = np.float32(r * r)
    fh = []; fx = []; fxy = []; fullq = 0; filled = 0
    for i in range(m):
        d0 = (x - y[i]).astype(np.float32)
        a = np.zeros(n, np.float32)
        for j in range(D):
            a = (a + (d0[:, j] * d0[:, j]).astype(np.float32)).astype(np.float32)
        h = int((a <= r2).sum())
        fh.append(h); filled += min(h, K); fullq += int(h >= K)
        fx.append(int((np.abs(d0[:, 0]) <= r).sum()))
        if D >= 2:
            s2 = (d0[:, 0] * d0[:, 0]).astype(np.float32)
            s2 = (s2 + (d0[:, 1] * d0[:, 1]).astype(np.float32)).astype(np.float32)
            fxy.append(int((s2 <= r2).sum()))
        else:
            fxy.append(h)
    print("== %s  m=%d K=%d n=%d D=%d r=%.4f r2=%.6f" % (tag, m, K, n, D, r, r2))
    print("   filled=%d/%d (%.1f%%)  full_q=%d/%d  mean hits/q=%.1f" % (filled, m * K, 100.0 * filled / (m * K), fullq, m, np.mean(fh)))
    fa = stats(fh, n, 'f_hit')
    print("   f_hit  walked(as kernel records) = |{d2<=r2}| capped at K: mean=%.3f" % (np.mean([min(h, K) for h in fh]) / n))
    fb = stats(fx, n, 'f_x')
    fc = stats(fxy, n, 'f_xy')
    for name, v in (('f_hit', fa), ('f_x', fb), ('f_xy', fc)):
        print("   %s ceil64 mean-lane frac = %.4f" % (name, ceil64(round(v.mean() * n)) / n))
    # ---- cost model: unit = 1 pass = one op over `n`(=al) lanes for one query ----
    P = 0.0489          # us per pass (measured: 9 passes x 4 queries = 1.76 us, blockDim 19)
    P_emp = 0.0225      # us per pass (realized, from v2335: 2 passes saved -> -0.180 us, 4 queries)
    def net(name, gate, ncomp, body, f):
        print("   %s: gate=%.1f + %d*cg + %.1f*body  (f=%.4f)" % (name, gate, ncomp, body, f))
        for cg in (0.5, 1.0, 1.5, 2.0, 3.0, 3.4):
            tot = gate + ncomp * cg + body * f
            print("      cg=%.1f -> %.2f passes  vs 9  = %+.1f%%  (%.3f us @nominal, %.3f us @realized)" %
                  (cg, tot, 100.0 * (tot / 9.0 - 1.0), (tot - 9) * P, (tot - 9) * P_emp))
    ga = ceil64(round(fb.mean() * n)) / n
    gc = ceil64(round(fc.mean() * n)) / n
    print("-- scheme A (1-axis gate: Sub+Abs+Compare = 3, compact 3 planes, body 8+1=9)")
    net('A ', 3.0, 3.0, 9.0, ga)
    print("-- scheme B (2-axis gate, FMA form: Sub,Mul,Sub,MulAddDst,Compare = 5; compact 2 planes; body Sub+MulAddDst+Compare = 3)")
    net('B ', 5.0, 2.0, 3.0, gc)
    print("-- scheme B' (2-axis gate, no FMA: 6; compact 2; body 3+1=4)")
    net("B'", 6.0, 2.0, 4.0, gc)

main()
