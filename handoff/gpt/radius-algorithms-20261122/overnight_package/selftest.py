from __future__ import annotations
import numpy as np
from reference_variants import baseline, VARIANTS


def main():
    rng=np.random.default_rng(20261122); cases=0
    for n in (1,2,7,33,65,129,513):
      for m in (1,3,8):
       for d in (2,3,4,9):
        for k in (1,2,4,8,16,20):
         for radius in (0.01,0.2,2.0,0.0):
          x=rng.normal(size=(n,d)).astype(np.float32); y=rng.normal(size=(m,d)).astype(np.float32)
          if n and m: x[0]=y[0]
          # duplicate and exact tie controls
          if n>3: x[1]=x[2]
          if n>4: x[3]=y[0]
          ref=baseline(x,y,radius,k,True)
          for name,fn in VARIANTS.items():
            got=fn(x,y,radius,k,True)
            assert got.tobytes()==ref.tobytes(), (name,n,m,d,k,radius)
          cases+=1
    # NaN input must not create admitted results and must preserve sentinel layout.
    x=np.zeros((9,3),np.float32); y=np.zeros((2,3),np.float32); x[2,1]=np.nan
    ref=baseline(x,y,.5,8,False)
    for name,fn in VARIANTS.items(): assert fn(x,y,.5,8,False).tobytes()==ref.tobytes(),name
    # Adversarial controls: non-finite query/candidate values, signed zero,
    # duplicate distances, empty candidate sets, and radius overflow.  These
    # are deliberately separate from random coverage so a kernel cannot pass
    # by relying on a benign distribution.
    controls = [
      # NaN in a query must reject every candidate, while the other query is
      # still evaluated normally.
      (np.array([[0.,0.], [1.,0.], [2.,0.]], np.float32),
       np.array([[np.nan,0.], [0.,0.]], np.float32), 1.1, 4, False),
      # +inf/-inf and a very large radius exercise finite-distance guards and
      # radius-square overflow without admitting invalid rows.
      (np.array([[np.inf,0.], [-np.inf,0.], [0.,0.]], np.float32),
       np.array([[0.,0.]], np.float32), 1e20, 8, False),
      # Equal distances and duplicate rows must use the lower candidate index.
      (np.array([[1.,0.], [-1.,0.], [1.,0.], [-1.,0.]], np.float32),
       np.array([[0.,0.]], np.float32), 1.01, 4, False),
      # Empty/zero-radius/zero-K shapes preserve sentinel and output shape.
      (np.empty((0,3), np.float32), np.empty((2,3), np.float32), 1., 3, False),
      (np.zeros((3,0), np.float32), np.zeros((1,0), np.float32), 1., 0, False),
    ]
    for x,y,radius,k,ignore_same in controls:
      ref=baseline(x,y,radius,k,ignore_same)
      for name,fn in VARIANTS.items():
        got=fn(x,y,radius,k,ignore_same)
        assert got.shape==ref.shape and got.tobytes()==ref.tobytes(), (name, x.shape, y.shape, radius, k)
    print(f'exact reference regression: {cases} cases x {len(VARIANTS)} variants + NaN control = PASS')

if __name__=='__main__': main()
