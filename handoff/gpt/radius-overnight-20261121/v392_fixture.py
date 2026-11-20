#!/usr/bin/env python3
"""One-block v392 prefix-hit/miss skew diagnostic; optional sandbox A/B."""
import argparse
from pathlib import Path
import shutil
import sys
import tempfile
import numpy as np

N,M,K,D,BN,R=2048,640,64,2,40,.25

def make():
    x=np.full((N,D),8.,dtype='<f4')
    x[:K]=0.
    x[-K:]=2.
    qid=np.arange(M,dtype=np.int64)
    q0=np.arange(576,dtype=np.int64)
    q1=np.arange(576,640,dtype=np.int64)
    def perm(lateness):
        built=[]; e,l=0,0
        for n1 in lateness:
            assert n1<16 # each duplicated boundary query is early
            n0=16-n1
            built.extend(q0[e:e+n0]); built.extend(q1[l:l+n1])
            e+=n0; l+=n1
        assert (e,l)==(576,64)
        return np.array(built,dtype=np.int64)
    cluster=perm([1]*4+[0]*32+[15]*4)
    spread=perm([2]*24+[1]*16)
    out={}
    for tag,p in [('cluster',cluster),('spread',spread)]:
        assert np.array_equal(np.sort(p),qid)
        late=p>=576
        y=np.repeat(np.where(late,2.,0.)[:,None],D,axis=1).astype('<f4')
        j=np.empty((M,K),dtype='<i8')
        for point,take in [(0.,~late),(2.,late)]:
            delta=np.subtract(x,np.float32(point),dtype=np.float32)
            squared=np.multiply(delta,delta,dtype=np.float32)
            jj=np.flatnonzero(np.add(squared[:,0],squared[:,1],dtype=np.float32)<=np.float32(R*R))
            assert len(jj)==K
            assert np.count_nonzero(jj<128)==(0 if point else K)
            j[take]=jj
        o=np.stack([np.broadcast_to(qid[:,None],j.shape),j])
        out[tag]=(p,y,o,late)
    pa,ya,oa,_=out['cluster']; pb,yb,ob,_=out['spread']
    inv_a=np.argsort(pa); inv_b=np.argsort(pb)
    assert np.array_equal(ya[inv_a],yb[inv_b])
    assert np.array_equal(oa[1,inv_a],ob[1,inv_b])
    assert np.array_equal(pa[oa[0]][inv_a],pb[ob[0]][inv_b])
    return x,out

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--write',type=Path)
    ap.add_argument('--sandbox',type=Path,help='optional original 04_sandbox path')
    ap.add_argument('--candidate',type=Path,help='optional v392 radius.cpp; requires sandbox')
    a=ap.parse_args()
    assert not a.candidate or a.sandbox
    x,arms=make()
    for tag,(_,_,_,late) in arms.items():
        for off0 in [0,8]:
            owners=[late[i*16:min(M,(i+1)*16+bool(off0))] for i in range(BN)]
            if off0: owners[-1]=np.concatenate([owners[-1],late[:1]]) # extra row1 seam call
            print(tag,'off',off0,'max late',max(sum(q) for q in owners),
                  'late total',sum(sum(q) for q in owners),
                  'max q/core',max(map(len,owners)),'total q',sum(map(len,owners)))
    if a.write:
        a.write.mkdir(parents=True,exist_ok=True)
        x.tofile(a.write/'x.bin')
        np.array([0,N],dtype='<i8').tofile(a.write/'ptr_x.bin')
        np.array([0,M],dtype='<i8').tofile(a.write/'ptr_y.bin')
        for tag, (p,y,o,_) in arms.items():
            y.tofile(a.write/f'y-{tag}.bin')
            o.astype('<i8').tofile(a.write/f'out-{tag}.bin')
            p.astype('<i8').tofile(a.write/f'origid-{tag}.bin')
    if a.sandbox:
        sys.argv[:]=sys.argv[:1]
        with tempfile.TemporaryDirectory(prefix='skew-v392-') as work:
            w=Path(work); copied=w/'sandbox'
            shutil.copytree(a.sandbox,copied,ignore=shutil.ignore_patterns('_out','__pycache__'))
            suite=copied/'suite.py'; source=suite.read_text(encoding='utf-8')
            assert source.count('sys.exit(main())')==1
            scope={'__file__':str(suite)}
            exec(compile(source.replace('sys.exit(main())',''),str(suite),'exec'),scope)
            ab=scope['ab']
            kernels=[('v373',a.sandbox/'work'/'radius.cpp')]
            if a.candidate: kernels.append(('candidate',a.candidate))
            for label,p in kernels:
                scope['KERNEL']=str(p.resolve())
                exe=scope['compose'](True,label)
                for tag,(_,y,oracle,_) in arms.items():
                    case=ab.REF._mk_case(x,y,R,K,[0,N],[0,M],ignore_same=False,dtype='f32')
                    raw,err=ab.run(exe,case,str(w/f'{label}-{tag}.txt'),bn=BN)
                    assert raw is not None,err
                    words=np.array([int(z) for z in raw.split()],dtype=np.int64)
                    assert words[0]==M*K and np.array_equal(words[1:],oracle.ravel()),(label,tag)
                    print('PASS sandbox',label,tag,'40 owner intervals, both rows')
if __name__=='__main__': main()
