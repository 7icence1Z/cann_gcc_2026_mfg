"""CPU original-order block minima versus individual radial rejections; no device."""
import math
import numpy as np

EPS=2.**-19
TINY=2.**-110
TARGET=107.554/469
Q=128
N=512

def d2(x,y):
    d=np.subtract(x,y,dtype=np.float32)
    z=np.multiply(d,d,dtype=np.float32)
    s=z[...,0]+z[...,1]
    return s+z[...,2] if x.shape[-1]==3 else s

def upper(v):
    return np.asarray(v,dtype=np.float64)*(1+EPS)+TINY

def lower(v):
    return np.maximum(0,np.asarray(v,dtype=np.float64)*(1-EPS)-TINY)

def fixture(d,kind):
    rng=np.random.default_rng(80872+d)
    axes=rng.normal(size=(N,d))
    axes/=np.linalg.norm(axes,axis=1,keepdims=True)
    x=axes*rng.uniform(1.026,1.033,size=(N,1))
    qa=rng.normal(size=(Q,d))
    qa/=np.linalg.norm(qa,axis=1,keepdims=True)
    y=qa*rng.uniform(0,.02,size=(Q,1))
    if kind=="one_per_block":
        x[::64]*=.1
    elif kind=="one_extra_in_one_block":
        x[::64]*=.1
        x[3*64+17]*=.1
    elif kind=="two_per_block":
        x[::64]*=.1
        x[1::64]*=.1
    elif kind=="same_eight_together":
        x[:8]*=.1
    elif kind=="offset_queries":
        y[:,0]+=.18
    elif kind=="mixed_inlier_queries":
        y[::8,0]+=.18
    elif kind=="near_boundary":
        x=axes*np.float64(np.nextafter(np.float32(1),np.float32(2)))
        y[:]=0
    elif kind=="uniform":
        x=rng.uniform(-1.6,1.6,size=(N,d))
    elif kind!="shell":
        raise ValueError(kind)
    return x.astype(np.float32),y.astype(np.float32)

def order2(mask,i,k,self_ignore):
    if self_ignore and i<len(mask):
        mask=mask.copy()
        mask[i]=False
    h=np.flatnonzero(mask)[:k]
    y=np.full((2,k),-1,dtype=np.int64)
    y[0,:len(h)]=i
    y[1,:len(h)]=h
    return y

def main():
    # Unit prices below are logical source-byte proxies, NOT hardware latency.
    print("D fixture blocks_retained top2_admitted top2_padded_lanes_fraction exact_refine_frac scalar_refine_budget_proxy")
    checked=0
    for d in (2,3):
        for kind in ("shell","one_per_block","two_per_block","one_extra_in_one_block","same_eight_together","offset_queries","mixed_inlier_queries","near_boundary","uniform"):
            x,y=fixture(d,kind)
            l=lower(d2(x,np.zeros(d,np.float32)))
            t=(np.sqrt(upper(d2(y,np.zeros(d,np.float32))))+math.sqrt(float(upper(1.))))**2
            t=t*(1+2.**-40)+TINY
            # Include both sides of the radial triangle bound in the one-lane arm.
            # Upper score and lower query norm produce an inner cutoff; ignore if q<r.
            lo=np.maximum(0., np.sqrt(lower(d2(y,np.zeros(d,np.float32))))-math.sqrt(float(upper(1.))))**2
            lo=np.maximum(0.,lo*(1-2.**-40)-TINY)
            radii=upper(d2(x,np.zeros(d,np.float32)))
            m=(l[None,:]<=t[:,None])&(radii[None,:]>=lo[:,None])
            b=np.broadcast_to((l.reshape(-1,64).min(axis=1)[None,:]<=t[:,None])[:,:,None],(Q,N//64,64)).reshape(Q,N)
            group=l.reshape(-1,64)
            indices=np.argsort(group,axis=1,kind="stable")[:,:2]
            mins=np.take_along_axis(group,indices,axis=1)
            reject=mins[:,0][None,:]>t[:,None]
            only=(~reject)&(mins[:,1][None,:]>t[:,None])
            admit=np.all(reject|only,axis=1)
            coarse=np.ones_like(m)   # Whole tile fallback on ambiguity; avoids 8 vector calls.
            for i in np.flatnonzero(admit):
                coarse[i]=False
                g=np.flatnonzero(only[i])
                coarse[i,g*64+indices[g,0]]=True
            lanes=np.where(admit,np.where(only.any(axis=1),64,0),N).mean()/N
            for i,q in enumerate(y):
                exact=(d2(x,q)<=1.)
                assert not np.any(exact&~m[i])
                assert not np.any(exact&~b[i])
                assert not np.any(exact&~coarse[i])
                for k in (7,64):
                    oracle=order2(exact,i,k,True)
                    assert np.array_equal(oracle,order2(exact&m[i],i,k,True))
                    assert np.array_equal(oracle,order2(exact&b[i],i,k,True))
                    assert np.array_equal(oracle,order2(exact&coarse[i],i,k,True))
                    checked+=1
            # Optimistic single-sided cost: one shared full-equivalent build per
            # owner, read one FP32 plane plus one packed mask (ignore inner cut).
            # Does not charge unchanged costs or count conversion/scalar sync;
            # required maximum scalar per-candidate cost in baseline lane units,
            # NOT the actual price. Full resident work, no rounding benefit.
            frac=float(m.mean())
            bpl=44 if d==2 else 72
            budget=TARGET-1./Q-4.125/bpl
            price=budget/frac if frac else float("inf")
            print(d,kind,f"{b.mean():.6f}",f"{admit.mean():.6f}",f"{lanes:.6f}",f"{frac:.6f}",f"{price:.3f}")
    print(f"PASS {checked} two-row CPU queries each arm")
if __name__=="__main__":
    main()
