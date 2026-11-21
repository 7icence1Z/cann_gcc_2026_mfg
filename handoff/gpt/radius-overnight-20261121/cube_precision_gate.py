"""Radius Cube precision gates. CPU arithmetic/census only, not CANN.
Run: python3 -B cube_precision_gate.py <research-pack/04_sandbox/suite.py>
Only reads fixture configuration via AST. No NPU, ACL, login, or Judge.

Exact route: a shared dyadic scale and |integer coords| <= 1182 mean
3*(2*1182)^2 = 16765488 < 2**24; integer factors fit fp16 and all
ordered FP32 squares/adds and norm–dot steps are exact. 2**e, e in
[-50,49], ensures nonzero differences and their squares are normal.
Finite normal input and zero only. Directional threshold equals floor
of literal baseline r2 / scale**2. Next gate: representative block-pair
coverage, not stock generator coverage. No data signature.

Guard-band route: for normalized finite D2/D3 points, records errors
from fp16 input conversion, FP32 dot/norm/epilogue, and baseline FP32
distance arithmetic. Ambiguous points must use original FP32 chain.
No target instruction, use of a common origin, or exact device math
mode is inferred. Any production gate must cover actual coordinate
rebase rounding and construct outward-rounded thresholds. The band
saves refinement, not the all-pairs score stream; stop if full transport
and exact consumer cannot beat baseline. Preserve original j and both
output rows; these CPU tests check the predicate, not NPU compaction.
"""
import ast
import math
from pathlib import Path
import zlib
import sys
import numpy as np

# 3*(2*1182)^2 = 16,765,488 < 2^24.
U = 1182
QG, XT = 64, 2048

def required_lowbit(a):
    """Maximum e per entry for exact multiple of 2**e; zero is unconstrained."""
    a = np.ascontiguousarray(a, dtype=np.float32)
    b = a.view(np.uint32)
    exp = ((b >> 23) & 255).astype(np.int32)
    sig = (b & ((1<<23)-1)) | (1<<23)
    lowbit = sig & (np.uint32(0) - sig)
    p = np.frexp(lowbit.astype(np.float64))[1] - 1
    return np.where(a == 0, 500, np.where((exp == 0)|(exp == 255), -500, exp - 150 + p))

def facts(a, block):
    return [(int(np.min(required_lowbit(z))), float(np.max(np.abs(z))), len(z))
            for i in range(0, len(a), block) for z in [a[i:i+block]]]

def coverage(x,y):
    xf,yf=facts(x,XT),facts(y,QG)
    ok=n=0
    for ex, ax, nx in xf:
        for ey, ay, ny in yf:
            e=min(ex,ey,49)
            n += nx*ny
            if e >= -50 and max(ax, ay) <= math.ldexp(U, e):
                ok += nx*ny
    return ok,n

def scores(x,y,e):
    a=np.ldexp(x.astype(np.float32),e)
    b=np.ldexp(y.astype(np.float32),e)
    z=a[None,:,:]-b[:,None,:]
    t=z*z
    ref=t[:,:,0]+t[:,:,1]
    if x.shape[1]==3: ref=ref+t[:,:,2]
    # Discrete exactly representable coordinates stored in fp16; multiply/accumulate fp32.
    xx=x.astype(np.float16).astype(np.float32)
    yy=y.astype(np.float16).astype(np.float32)
    dot=yy@xx.T
    d=(np.sum(xx*xx,axis=1)[None,:]+np.sum(yy*yy,axis=1)[:,None])-np.float32(2)*dot
    assert np.array_equal(ref,np.ldexp(d,2*e))
    for j in [(0,0), (1,3), (-1,-1)]:
        v=ref[j]
        for r2 in (np.nextafter(v,np.float32(-np.inf)),v,np.nextafter(v,np.float32(np.inf))):
            thresh=math.floor(math.ldexp(float(r2),-2*e))
            assert np.array_equal(ref<=r2,d<=thresh)
    return ref.size

def census_main(path):
    cases=[ast.literal_eval(n.value) for n in ast.parse(path.read_text()).body if
           isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="CASES" for t in n.targets)][0]
    def cloud(g,n,d,half):
        return (g.integers(-half,half+1,size=(n,d))*0.5).astype(np.float32)
    totals={"stock": [0,0,0], "continuous FP32 counterpart":[0,0,0],
            "continuous FP16 counterpart":[0,0,0]}
    for name,n,m,d,k,r,dt,ign,same,half in cases:
        g=np.random.default_rng(zlib.crc32(name.encode()) & 0xFFFF)
        x=cloud(g,n,d,half); y=x if same else cloud(g,m,d,half)
        ca=g.uniform(-half/2,half/2,size=(n,d));cb=ca if same else g.uniform(-half/2,half/2,size=(m,d))
        for group,a,b in [("stock",x,y),("continuous FP32 counterpart",ca.astype(np.float32),cb.astype(np.float32)),
                          ("continuous FP16 counterpart",ca.astype(np.float16).astype(np.float32),cb.astype(np.float16).astype(np.float32))]:
            yes,total=coverage(a,b)
            totals[group][0]+=yes;totals[group][1]+=total;totals[group][2]+=(yes==total)
    for group,(yes,total,full) in totals.items():
        print(f"{group}: {yes}/{total} pair slots ({yes/total:.3%}), {full}/29 whole fixtures")
    rng=np.random.default_rng(42); n=0
    for d in (2,3):
        for e in (-50,-12,-1,0,12,49):
            x=rng.integers(-U,U+1,size=(259,d)).astype(np.int32)
            y=rng.integers(-U,U+1,size=(64,d)).astype(np.int32)
            x[0]=U;y[0]=-U
            x[1]=0;y[1]=0
            n+=scores(x,y,e)
    print(f"{n} bit-exact d2 comparisons plus below/equal/above threshold checks (CPU only)")


UR=2.0**-24
FLOOR=32.0*np.finfo(np.float32).tiny

def maxnorm(v):
    return float(np.max(np.linalg.norm(v,axis=1)))

def compare(x,y,r2,center):
    a=x.astype(np.float64)-center
    b=y.astype(np.float64)-center
    ha=a.astype(np.float16).astype(np.float32)
    hb=b.astype(np.float16).astype(np.float32)
    aa=ha.astype(np.float64);bb=hb.astype(np.float64)
    ea=maxnorm(a-aa);eb=maxnorm(b-bb)
    ax=maxnorm(aa);bx=maxnorm(bb)
    e=ea+eb
    # triangle bound for ||(a-b)||² versus ||(ha-hb)||².
    quant=2*(ax+bx)*e+e*e
    # up to D=3 products, 2 adds, two norm combination steps and +/-dot.
    # FP16 operand products exact in FP32; 16u bound deliberately slack.
    cube=16*UR*(ax*ax+bx*bx)+FLOOR
    # original 3 subtract + 3 mul +2 add path, 8u relative generous.
    baseline=8*UR*(maxnorm(a)+maxnorm(b))**2+FLOOR
    eps=np.nextafter(quant+cube+baseline,np.inf)
    h=np.sum(ha*ha,axis=1)[None,:]+np.sum(hb*hb,axis=1)[:,None]-np.float32(2)*(hb@ha.T)
    d=x[None,:,:]-y[:,None,:]; z=d*d
    ref=z[:,:,0]+z[:,:,1]
    if x.shape[1]==3:ref=ref+z[:,:,2]
    assert np.all(np.abs(h.astype(np.float64)-ref)<=eps)
    lo=h.astype(np.float64)-eps
    hi=h.astype(np.float64)+eps
    yes=hi<=r2
    no=lo>r2
    assert np.all(ref[yes]<=r2) and np.all(ref[no]>r2)
    return 1.0-float(np.mean(yes|no))

def guard_main():
    rng=np.random.default_rng(20261121)
    for d in (2,3):
        x=rng.uniform(-1,1,(2048,d)).astype(np.float32)
        y=rng.uniform(-1,1,(64,d)).astype(np.float32)
        for r in (.02,.1,.4):
            print(f"uniform D{d} r={r:g}: ambiguous {compare(x,y,np.float32(r*r),0):.3%}")
        a=rng.normal(size=(2048,d)); a*=.4/np.linalg.norm(a,axis=1)[:,None]
        x=a.astype(np.float32)
        y=np.zeros((64,d),np.float32)
        print(f"shell D{d} r=.4: ambiguous {compare(x,y,np.float32(.16),0):.3%}")
        x=(.5*rng.uniform(-1,1,(2048,d))+1024).astype(np.float32)
        y=(.5*rng.uniform(-1,1,(64,d))+1024).astype(np.float32)
        print(f"offset D{d} r=.1: origin0 {compare(x,y,np.float32(.01),0):.3%}, recentered {compare(x,y,np.float32(.01),1024):.3%}")
if __name__ == "__main__":
    if len(sys.argv)!=2:
        raise SystemExit("usage: cube_precision_gate.py path/to/04_sandbox/suite.py")
    census_main(Path(sys.argv[1]))
    guard_main()
