"""X-axis prefix bitmaps; exact FP32 cut proof and stable first-K on CPU."""
import argparse
import numpy as np

NB, K = 2048, 64


def square(x, q):
    dx = np.subtract(x, q, dtype=np.float32)
    return np.multiply(dx, dx, dtype=np.float32)


def exact(x, q, rr):
    return np.add(square(x[:, 0], q[0]), square(x[:, 1], q[1]), dtype=np.float32) <= rr


def mask(v):
    return int.from_bytes(np.packbits(v, bitorder='little').tobytes(), 'little')


def indices(bits):
    while bits:
        lsb = bits & -bits
        yield lsb.bit_length()-1
        bits ^= lsb


def prefix(v, bins):
    if not np.isfinite(v).all():
        return None
    # Double here changes placement only; actual stored thresholds are FP32.
    # Duplicated cut values are fine: P(t) is nested even if some bins are empty.
    ends = np.linspace(float(v.min()), float(v.max()), bins+1, dtype=np.float64)
    cuts = ends[1:-1].astype(np.float32)
    return cuts, [mask(v <= t) for t in cuts]


def restrict(tab, q, rr, allbits):
    cuts, p = tab
    cut_ineligible = square(cuts, q) > rr
    left = np.flatnonzero((cuts < q) & cut_ineligible)
    right = np.flatnonzero((cuts > q) & cut_ineligible)
    low = p[left[-1]] if len(left) else 0
    high = p[right[0]] if len(right) else allbits
    assert low & ~high == 0
    # Finite-vector monotone arithmetic proves every set low bit is outside.
    # Keep x==the upper cut conservatively, as well as the whole edge bin.
    diff = high-low
    assert diff == (high & ~low)
    return diff


def rows(x, y, r, bins, ig):
    rr = np.float32(r)*np.float32(r)
    want, got = [list() for _ in y], [list() for _ in y]
    exact_lanes = dense_lanes = attempted = fallback = empty = 0
    for base in range(0, len(x), NB):
        seg = x[base:base+NB]
        al = (len(seg)+63)//64*64
        p = [prefix(seg[:, axis], bins) for axis in range(2)]
        full = (1<<len(seg))-1
        for i, q in enumerate(y):
            if len(want[i]) >= K:
                assert got[i] == want[i]
                continue
            truth = exact(seg,q,rr)
            js = np.flatnonzero(truth)
            want[i].extend(base+j for j in js if not ig or base+j != i)
            del want[i][K:]
            dense_lanes += al
            if any(tab is None for tab in p) or not np.isfinite(q).all() or not np.isfinite(rr) or rr<=0:
                cand = np.arange(len(seg))
            else:
                attempted += 1
                p0,p1 = [restrict(tab,q[a],rr,full) for a,tab in enumerate(p)]
                both = p0&p1
                assert mask(truth)&~both == 0
                padded = (both.bit_count()+63)//64*64
                if padded == 0:
                    empty += 1
                if padded * 2 > al:
                    fallback += 1
                    cand = np.arange(len(seg))
                else:
                    cand = np.fromiter(indices(both), dtype=np.int32)
            exact_lanes += (len(cand)+63)//64*64
            got[i].extend(base+j for j in cand[exact(seg[cand],q,rr)] if not ig or base+j != i)
            del got[i][K:]
            assert got[i] == want[i], (base,i,want[i],got[i])
    def export(data):
        out = np.full((2,len(y),K),-1,dtype='<i8')
        for i, h in enumerate(data):
            out[0,i,:len(h)],out[1,i,:len(h)] = i,h
        return out.tobytes()
    assert export(want) == export(got)
    return exact_lanes/dense_lanes, attempted, fallback, empty


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--seed',type=int,default=468)
    args=p.parse_args()
    g=np.random.default_rng(args.seed)
    x=g.uniform(-1,1,(4097,2)).astype('f4')
    y=g.uniform(-1,1,(128,2)).astype('f4')
    # Force ±ULP, equality, self pairs, and hits on independent tile seams.
    r=np.float32(.125)
    y[:2]=0
    x[[0,2047,2048,4095,4096]]=[[0,0],[r,0],[np.nextafter(r,np.float32(np.inf)),0],
                               [np.nextafter(r,np.float32(0)),0],[0,-r]]
    weird=x.copy()
    weird[-3]=[np.nan,np.inf]
    bad_y=y.copy()
    bad_y[-2]=[-np.inf,np.nan]
    cases=[('narrow',x,y,r),('wide',x,y,.50),
           ('cluster',x*.02,y*.02,r),('nonfinite',weird,bad_y,r),
           ('translated',x+np.float32(1000),y+np.float32(1000),r)]
    with np.errstate(over='ignore',invalid='ignore'):
        for name,a,b,d in cases:
            for bins in (8,16):
                f,attempt,fall,empty=rows(a,b,d,bins,True)
                print(f'{name:10s} bins={bins:2} padded_exact={f:.4f} attempted={attempt} dense={fall} empty={empty}')
    print(f'PASS {len(cases)*2} complete two-row buffers and {len(cases)*2*len(y)} first-K results')


if __name__=='__main__':
    main()
