"""Force each new capacity with independent two-row replay and active trace."""
import hashlib, shutil, sys, tempfile
from pathlib import Path
import numpy as np
from shrink import build
box,src = [Path(x).resolve() for x in sys.argv[1:]]
sys.argv[:] = sys.argv[:1]
base = src.read_bytes()
arm = build(base)
pin=lambda s:hashlib.sha1(b'blob '+str(len(s)).encode()+b'\0'+s).hexdigest()
print('candidate',pin(arm))
with tempfile.TemporaryDirectory() as tmp:
    t=Path(tmp)
    shutil.copytree(box,t/'s',ignore=shutil.ignore_patterns('_out','__pycache__'))
    p=t/'s'/'suite.py'; ctx={'__file__':str(p)}
    exec(compile(p.read_text().replace('sys.exit(main())',''),str(p),'exec'),ctx)
    ex=[]
    for name,blob in [('base',base),('arm',arm)]:
        s=blob.decode()
        tag='    // 静态闸：UB 预算 196608 B。'
        assert s.count(tag)==1
        s=s.replace(tag,'    fprintf(stderr,"QM %lld %lld %lld %u\\n",(long long)qs0,(long long)qs1,(long long)QM,wEnd);\n'+tag)
        f=t/(name+'.cpp'); f.write_text(s)
        ctx['KERNEL']=str(f); ex.append(ctx['compose'](True,name))
    ab=ctx['ab']; total=0
    for dt,d,k,n in [('f32',2,32,650),('f32',2,64,4800),('f16',2,64,4800),('f32',3,64,4800),('f16',3,64,4800)]:
        for m,bn in ((1,1),(17,1),(31,1),(129,4),(513,1)):
            x=np.zeros((n,d),dtype=np.float32)
            x[:,0]=(np.arange(n)%9)*2
            y=np.zeros((m,d),dtype=np.float32)
            y[:,0]=(np.arange(m)%10)*2
            ref=np.full((2,m,k),-1,dtype='<i8')
            for qi in range(m):
                j=np.flatnonzero((x[:,0]==y[qi,0])&(np.arange(n)!=qi))[:k]
                ref[0,qi,:len(j)]=qi
                ref[1,qi,:len(j)]=j
            spec=ab.REF._mk_case(x,y,.25,k,[0,n],[0,m],ignore_same=True,dtype=dt)
            traces=[]
            for exe in ex:
                o,err=ab.run(exe,spec,str(t/'out.txt'),bn=bn)
                assert o is not None,err
                _,payload=o.split(b'\n',1)
                assert np.fromstring(payload.decode(),dtype='<i8',sep=' ').tobytes()==ref.tobytes(),(dt,d,k,n,m,bn)
                traces.append([tuple(map(int,l.split()[1:])) for l in err.splitlines() if l.startswith('QM ')])
                total+=1
            assert traces[0] and len(traces[0])==len(traces[1])
            for (lo,hi,q0,w0),(lo1,hi1,q1,w1) in zip(*traces):
                assert (lo,hi)==(lo1,hi1)
                assert q0==512 and q1==max(1,min(512,hi-lo))
                assert w0-w1==(4+(d==3))*(2048-((q1+15)//16)*64)
            print(dt,d,k,n,m,bn,'candidate',traces[1],'saved',[a[-1]-b[-1] for a,b in zip(*traces)])
    print(total,'complete two-row oracle comparisons; CPU shim only')
