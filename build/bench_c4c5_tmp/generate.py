import numpy as np,pathlib,json,time
base=pathlib.Path('/tmp/bench_c4c5_40aiv/fix');base.mkdir(parents=True,exist_ok=True)
meta=[]
for case,n,m,D,dt,L,radii in [('c4',20480,20480,2,np.float32,4.1,[.1,.126,2.]),('c5',60000,5120,3,np.float16,10.,[.5,.635,2.])]:
    rs=np.random.RandomState(20261206)
    x=(rs.uniform(0,L,(n,D))).astype(dt);y=rs.uniform(0,L,(m,D)).astype(dt)
    xf=x.astype(np.float32);yf=y.astype(np.float32)
    outs=[np.full((2,m*64),-1,np.int64) for r in radii]; counts=[[] for r in radii]
    for start in range(0,m,64):
        stop=min(start+64,m);acc=np.zeros((stop-start,n),np.float32)
        for d in range(D):
            diff=yf[start:stop,None,d]-xf[None,:,d]
            acc+=diff*diff
        for ri,r in enumerate(radii):
            rr=np.float32(r)*np.float32(r)
            mask=acc<=rr
            counts[ri].extend(mask.sum(axis=1).tolist())
            for t in range(stop-start):
                h=np.flatnonzero(mask[t])[:64];i=start+t
                outs[ri][0,i*64:i*64+len(h)]=i
                outs[ri][1,i*64:i*64+len(h)]=h
    for ri,r in enumerate(radii):
        p=base/(case+'_'+str(r));p.mkdir(exist_ok=True)
        for name,a in [('x',x),('y',y),('ptrx',np.array([0,n],np.int64)),('ptry',np.array([0,m],np.int64)),('ref',outs[ri])]:a.tofile(p/(name+'.bin'))
        c=np.array(counts[ri]);item=dict(case=case,n=n,m=m,D=D,dtype='fp16' if dt==np.float16 else 'fp32',r=r,L=L,mean_h=float(c.mean()),min_h=int(c.min()),max_h=int(c.max()),full_fraction=float((c>=64).mean()),fixture=str(p),ncmp=2*m*64)
        meta.append(item);print(json.dumps(item),flush=True)
(base/'meta.json').write_text(json.dumps(meta,indent=2))
