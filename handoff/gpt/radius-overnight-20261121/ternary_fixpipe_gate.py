"""CPU-only exact-output falsifier for sign/unknown FixPipe score transport.
No proof of hardware encoding, clock, transport, workspace or speed.
Requires normalized finite inputs, common-origin rebase exact in the fixture,
FP16 stored features, IEEE FP32 accumulation, signed RNE + saturation.
"""
import math
import numpy as np

U=2.0**-24
FLOOR=32.0*np.finfo(np.float32).tiny

def encode(x,y,r2,c):
    a=x.astype(np.float64)-c
    b=y.astype(np.float64)-c
    # One dot product produces distance² minus radius² without emitting norms.
    left=np.column_stack((a, np.sum(a*a,axis=1), np.ones(len(a))))
    right=np.column_stack((-2*b, np.ones(len(b)), np.sum(b*b,axis=1)-float(r2)))
    ah=left.astype(np.float16).astype(np.float32)
    bh=right.astype(np.float16).astype(np.float32)
    mx=lambda a: np.max(np.abs(a),axis=0)
    # Product perturbation: (A-Ah)B + Ah(B-Bh).
    err=float(mx(left-ah)@mx(right)+mx(ah.astype(np.float64))@mx(right-bh))
    # Half products are exact in float32; sum length <=5. Loose cube RN bound.
    mag=float(mx(ah.astype(np.float64))@mx(bh.astype(np.float64)))
    err+=16*U*mag+FLOOR
    # Loose RN bound for original ordered FP32 subtraction/square/add chain.
    err+=8*U*float(np.sum((mx(a)+mx(b))**2))+FLOOR
    if not np.isfinite(err):
        raise ValueError("outside finite admitted domain")
    # FixPipe multiplier is dyadic (exactly representable in its shortened mantissa).
    # Half a quantization bin is at least 2x the analytic uncertainty.
    mul=2.0**min(40,math.floor(math.log2(.25/max(err,2.0**-42))))
    estimated=bh@ah.T
    code=np.clip(np.rint(estimated.astype(np.float64)*mul),-128,127).astype(np.int8)
    return code, estimated, err

def run(x,y,r,center):
    r2=np.float32(r*r)
    d=x[None,:,:]-y[:,None,:]; z=d*d
    base=z[:,:,0]+z[:,:,1]
    if x.shape[1]==3:base=base+z[:,:,2]
    expected=base<=r2
    code,estimated,err=encode(x,y,r2,center)
    assert np.all(np.abs(estimated.astype(np.float64)-(base.astype(np.float64)-r2))<=err)
    assert not np.any((code<0)&~expected)
    assert not np.any((code>0)&expected)
    candidate=(code<0)|((code==0)&expected)
    for mask in (candidate,expected):
        mask[np.arange(len(y)),np.arange(len(y))]=False
    for k in (1,7,64):
        def fill(m):
            out=np.full((2,len(m),k),-1,dtype=np.int64)
            for i,row in enumerate(m):
                hit=np.flatnonzero(row)[:k]
                out[0,i,:len(hit)]=i
                out[1,i,:len(hit)]=hit
            return out
        assert fill(candidate).tobytes()==fill(expected).tobytes()
    return np.mean(code==0),np.count_nonzero(code==-128),np.count_nonzero(code==127)

def main():
    rng=np.random.default_rng(20261121)
    total=0
    for d in (2,3):
        x=rng.uniform(-1,1,(2048,d)).astype(np.float32)
        y=rng.uniform(-1,1,(64,d)).astype(np.float32)
        cases=[(f'uniform {r}',x,y,r,0) for r in (.02,.1,.4,1.0,2.6)]
        xx=rng.normal(size=(2048,d));xx=(xx*.4/np.linalg.norm(xx,axis=1)[:,None]).astype(np.float32)
        cases += [('shell .4',xx,np.zeros_like(y),.4,0)]
        cases += [('rebase 1024',(.5*x+1024).astype(np.float32),(.5*y+1024).astype(np.float32),.1,1024)]
        for name,x1,y1,r,c in cases:
            f,neg,pos=run(x1,y1,r,c);total+=len(x1)*len(y1)
            print(f'D{d} {name}: refine {100*f:.3f}%, sat -/+ {neg}/{pos}')
    print(f'{total} pair states, zero false classifications; two-row first-K oracle passed (CPU only)')

if __name__=='__main__':
    main()
