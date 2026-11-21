#!/usr/bin/env python3
"""CPU-only exact control; does not claim AscendC, branch hit, or performance."""
import argparse
from itertools import product
from pathlib import Path
import shutil
import sys
import tempfile

import numpy as np

def main():
    pa=argparse.ArgumentParser()
    pa.add_argument("candidate",type=Path,help="candidate radius.cpp")
    pa.add_argument("sandbox",type=Path,help="unmodified v373 04_sandbox")
    pa.add_argument("--baseline",type=Path,help="defaults to sandbox/work/radius.cpp")
    a=pa.parse_args()
    sandbox=a.sandbox.resolve()
    candidate=a.candidate.resolve()
    base=(a.baseline or sandbox/"work/radius.cpp").resolve()
    if not all(p.is_file() for p in (candidate,base,sandbox/"suite.py")):
        pa.error("candidate, baseline and sandbox/suite.py must be files")
    sys.argv[:]=sys.argv[:1]
    with tempfile.TemporaryDirectory(prefix="radius-v392-directed-") as d:
        root=Path(d)
        copy=root/"sandbox"
        shutil.copytree(sandbox,copy,ignore=shutil.ignore_patterns("_out","__pycache__"))
        suite=copy/"suite.py"
        source=suite.read_text(encoding="utf-8")
        if source.count("sys.exit(main())")!=1:
            raise RuntimeError("suite.py entrypoint differs from v373 sandbox")
        scope={"__file__":str(suite)}
        exec(compile(source.replace("sys.exit(main())",""),str(suite),"exec"),scope)
        ab=scope["ab"]
        exes=[]
        for tag,p in (("baseline",base),("candidate",candidate)):
            scope["KERNEL"]=str(p)
            exes.append(scope["compose"](True,tag))
        specs=[
            # name, N, M, K, ignoreSelf, original j hits (or inclusive radius-boundary hits)
            ("first-128-fills",2048,1,64,False,range(64)),
            ("self-Kth-127",2048,1,64,True,[0,*range(64,128)]),
            ("self-Kth-128",2048,1,64,True,[0,*range(65,129)]),
            ("last-j2047",2048,1,64,False,range(1984,2048)),
            ("self-Kth-255",2048,1,64,True,[0,*range(192,256)]),
            ("self-Kth-256",2048,1,64,True,[0,*range(193,257)]),
            ("second-block-stage255",2561,1,64,False,[*range(63),2303]),
            ("second-block-stage256",2561,1,64,False,[*range(63),2304]),
            ("N257-padded-to-512",257,1,64,False,[*range(63),256]),
            ("second-block-required",2049,1,64,False,[*range(63),2048]),
            ("second-block-only",2049,1,64,False,[2048]),
            ("second-block-required-self",2049,1,64,True,[0,*range(65,128),2048]),
            ("partial-N511-last",511,1,64,False,[*range(63),510]),
            ("partial-N2047-last",2047,1,64,False,[*range(63),2046]),
            ("partial-N2577-last",2577,1,64,False,[*range(62),2048,2576]),
            ("partial-empty",2577,1,64,False,[]),
            ("independent-multiquery-self",2049,40,64,True,[*range(63),128,2048]),
        ]
        ntest=0
        for dim,dtype in product((2,3),("f32","f16")):
            for name,n,m,k,ign,raw in specs:
                # Nonmatches lie on the final axis only, so all D terms matter.
                # Every even-indexed selected j is exactly on the inclusive radius boundary.
                x=np.zeros((n,dim),dtype=np.float32)
                x[:,-1]=2.0
                for j in raw:
                    x[j,-1]=(j%2==0)*1.0
                y=np.zeros((m,dim),dtype=np.float32)
                case=ab.REF._mk_case(x,y,1.0,k,[0,n],[0,m],ignore_same=ign,dtype=dtype)
                result=[]
                for i,exe in enumerate(exes):
                    payload,err=ab.run(exe,case,str(root/f"{i}.txt"),bn=min(3,m))
                    if payload is None:
                        raise RuntimeError((name,dim,dtype,i,err))
                    result.append(payload)
                # Existing driver emits header E, then row0 tokens then row1.
                toks=[int(z) for z in result[0].split()]
                assert toks[0]==m*k and len(toks)==1+2*m*k,(name,"bad header")
                manual=np.full((2,m,k),-1,dtype=np.int64)
                for q in range(m):
                    hit=[j for j in raw if not ign or j!=q][:k]
                    manual[0,q,:len(hit)]=q
                    manual[1,q,:len(hit)]=hit
                assert toks[1:]==manual.ravel().tolist(),(name,dim,dtype,"baseline disagrees with manual j oracle")
                assert result[0]==result[1],(name,dim,dtype,ab.cmp_bytes(*result))
                ntest+=1
                print(f"PASS D{dim}/{dtype} {name}; q0 written={np.count_nonzero(manual[1,0]>=0)}, q0 final slot={manual[1,0,-1]}")
        print(f"PASS {ntest} directed CPU baseline/manual-oracle/candidate byte checks")

if __name__=="__main__":
    main()
