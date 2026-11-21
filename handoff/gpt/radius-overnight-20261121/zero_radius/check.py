"""Ensure zero setup guard really fires without swallowing tiny positive r."""
from pathlib import Path
import shutil,sys,tempfile
import numpy as np
from zero import build
box,src = [Path(x).resolve() for x in sys.argv[1:]]
sys.argv[:]=sys.argv[:1]
raw=src.read_bytes()
with tempfile.TemporaryDirectory() as tmp:
    t=Path(tmp)
    shutil.copytree(box,t/'s',ignore=shutil.ignore_patterns('_out','__pycache__'))
    p=t/'s'/'suite.py'; ctx={'__file__':str(p)}
    exec(compile(p.read_text().replace('sys.exit(main())',''),str(p),'exec'),ctx)
    ex=[]
    for name,blob in [('base',raw),('arm',build(raw))]:
        s=blob.decode()
        if name=='arm':
            q='    const bool zeroRadius = (a.r == 0.0f) && (a.r2 == 0.0f);'
            assert s.count(q)==1
            s=s.replace(q,q+'\n    fprintf(stderr,"ZEROGUARD %d\\n",zeroRadius ? 1 : 0);')
        f=t/(name+'.cpp'); f.write_text(s)
        ctx['KERNEL']=str(f); ex.append(ctx['compose'](True,name))
    ab=ctx['ab']; total=0
    for dt,d,n,k,m,bn in [('f32',2,2049,64,31,1),('f16',3,2049,64,513,1),('f16',2,257,64,129,4),('f32',3,513,64,37,4)]:
        x=np.zeros((n,d),np.float32); x[:,0]=np.arange(n)%2
        y=np.zeros((m,d),np.float32)
        for r in (0.,2.**-80,.25):
            want=np.full((2,m,k),-1,dtype='<i8')
            if r>0:
                for q in range(m):
                    j=np.flatnonzero((x[:,0]==0)&(np.arange(n)!=q))[:k]
                    want[0,q,:len(j)]=q; want[1,q,:len(j)]=j
            spec=ab.REF._mk_case(x,y,r,k,[0,n],[0,m],ignore_same=True,dtype=dt)
            for ai,exe in enumerate(ex):
                o,err=ab.run(exe,spec,str(t/'out.txt'),bn=bn)
                assert o is not None,err
                _,payload=o.split(b'\n',1)
                assert np.fromstring(payload.decode(),dtype='<i8',sep=' ').tobytes()==want.tobytes(),(dt,d,r,ai)
                if ai:
                    guards=[e for e in err.splitlines() if e.startswith('ZEROGUARD ')]
                    assert guards and all(e==f'ZEROGUARD {int(r==0)}' for e in guards),guards
                total+=1
            print(dt,d,n,k,m,bn,r,'guard',r==0,'full rows exact')
    print(total,'comparisons; CPU shim only')
