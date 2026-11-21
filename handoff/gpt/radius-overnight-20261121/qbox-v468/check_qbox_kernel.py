#!/usr/bin/env python3
"""Run fake-Ascend end-to-end controls on candidate(s); no hardware claim."""
import argparse
from pathlib import Path
import shutil
import sys
import tempfile
import numpy as np


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("sandbox",type=Path)
    ap.add_argument("base",type=Path)
    ap.add_argument("candidate",type=Path,nargs="+")
    ap.add_argument("--active",action="store_true",help="force production gate and count branches (CPU hooks)")
    a=ap.parse_args()
    sandbox=a.sandbox.resolve()
    entries=[a.base.resolve(),*(x.resolve() for x in a.candidate)]
    sys.argv[:]=sys.argv[:1]
    with tempfile.TemporaryDirectory(prefix="qbox-v468-test-") as td:
        root=Path(td); box=root/"sandbox"
        shutil.copytree(sandbox,box,ignore=shutil.ignore_patterns("_out","__pycache__"))
        suite=box/"suite.py"
        code=suite.read_text()
        assert code.count("sys.exit(main())")==1
        scope={"__file__":str(suite)}
        exec(compile(code.replace("sys.exit(main())",""),str(suite),"exec"),scope)
        ab=scope["ab"]; exes=[]
        for i,kernel in enumerate(entries):
            if a.active and i:
                data=kernel.read_text()
                hooks={
                    'qboxReady = qbox.Build(qy0, qy1, nq);':'qboxReady = qbox.Build(qy0, qy1, nq); fprintf(stderr, qboxReady ? "QBOX ready\\n" : "QBOX build-fail\\n");',
                    'if (count == 0u) { continue; }':'if (count == 0u) { fprintf(stderr, "QBOX empty\\n"); continue; }',
                    'packed = true;':'packed = true; fprintf(stderr, "QBOX pack\\n");',
                    'auto ij = ix.ReinterpretCast<int32_t>();':'fprintf(stderr, "QBOX dense-q\\n"); auto ij = ix.ReinterpretCast<int32_t>();',
                }
                for old,new in hooks.items():
                    assert data.count(old)==1,(kernel,old)
                    data=data.replace(old,new)
                kernel=root/f"instrumented_{i}.cpp"
                kernel.write_text(data)
            scope["KERNEL"]=str(kernel)
            exes.append(scope["compose"](True,f"v468Q{i}"))
        checks=0; queries=0
        from collections import Counter
        census=[Counter() for _ in exes]
        by_kind=[Counter() for _ in exes]
        for n in (255,256,1025,2048,2049,4097):
            for m in ((127,128,129,257,513) if a.active else (7,30,65)):
                for kind in ("cluster", "wide", "empty-then-late", "self-mixed", "x-nonfinite", "y-nonfinite", "radius-zero", "interior-grid") if a.active else ("cluster", "wide", "empty-then-late", "self-mixed", "x-nonfinite", "y-nonfinite", "radius-zero"):
                    rng=np.random.default_rng(n+m)
                    if kind=="interior-grid":
                        axis=(-1.,-.375,.375,1.)
                        sites=np.array([(i,j) for i in axis for j in axis],np.float32)
                        y=sites[np.arange(m)%16].copy()
                    else:
                        y=np.repeat(np.array([[-1,1],[1,-1],[-1,-1],[1,1]],np.float32),(m+3)//4,axis=0)[:m]
                    y=y[rng.permutation(m)]
                    x=rng.uniform(-3,3,(n,2)).astype(np.float32)
                    if kind in ("cluster","interior-grid"): x[::7]=y[0]
                    if kind=="wide": x[:]=y[2]
                    if kind=="empty-then-late": x[:]=10; x[-65:]=y[2]
                    if kind=="self-mixed":
                        j0=min(m,n); j1=min(m,n-j0)
                        x[:j0]=y[:j0]
                        x[j0:j0+j1,0]=np.nextafter(y[:j1,0]+np.float32(.25),np.float32(np.inf))
                        x[j0:j0+j1,1]=y[:j1,1]
                    if kind=="x-nonfinite": x[-1]=[np.nan,np.inf]
                    if kind=="y-nonfinite": y[-1]=[np.nan,-np.inf]
                    r=4.0 if kind=="wide" else (0.0 if kind=="radius-zero" else .25)
                    for ig in (False,True):
                        k=64 if a.active or kind=="wide" else 32
                        c=ab.REF._mk_case(x,y,r,k,[0,n],[0,m],ignore_same=ig,dtype="f32")
                        by=[]
                        for i,ex in enumerate(exes):
                            s,err=ab.run(ex,c,str(root/f"q{i}.txt"),bn=1)
                            if s is None: raise RuntimeError((n,m,kind,ig,i,err))
                            by.append(s)
                            marks=[ln.split()[1] for ln in err.splitlines() if ln.startswith("QBOX ")]
                            census[i].update(marks)
                            by_kind[i].update((kind,x) for x in marks)
                        for other in by[1:]:
                            assert by[0]==other,(n,m,kind,ig,ab.cmp_bytes(by[0],other))
                            checks+=1; queries+=m
        if a.active:
            for k,allmarks,bycase in zip(entries[1:],census[1:],by_kind[1:]):
                print(k.name, dict(sorted(allmarks.items())))
                print("by fixture class", dict(sorted(bycase.items())))
                assert all(allmarks[x] for x in ('ready','build-fail','empty','pack','dense-q'))
                assert not bycase.get(('y-nonfinite','pack'),0) or bycase.get(('y-nonfinite','build-fail'),0)
        print(f"{checks} fake Ascend complete-buffer comparisons / {queries} queries. No device proof.")
if __name__=="__main__":main()
